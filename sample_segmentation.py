"""
Basic 3D Slicer sample pipeline.

Loads the built-in MRHead sample volume, performs a threshold-based
segmentation, builds a 3D surface model, and exports artifacts:
  - segmentation.nii.gz   (label map)
  - head_model.stl        (3D surface mesh)
  - screenshot.png        (rendered 3D view, best-effort)

Run headlessly with:
  /Applications/Slicer.app/Contents/MacOS/Slicer \
      --no-main-window --python-script /Users/ArjunPrasad/Desktop/slicerimage/sample_segmentation.py

Everything writes into the OUTPUT_DIR below.
"""

import os
import slicer
from slicer.util import getNode

OUTPUT_DIR = "/Users/ArjunPrasad/Desktop/slicerimage/output"
os.makedirs(OUTPUT_DIR, exist_ok=True)


def log(msg):
    print("[sample] " + msg)


# ---------------------------------------------------------------------------
# 1. Load a built-in sample volume (downloads on first run, then cached)
# ---------------------------------------------------------------------------
import SampleData
log("Downloading / loading MRHead sample volume...")
volumeNode = SampleData.SampleDataLogic().downloadMRHead()
log("Volume loaded: %s" % volumeNode.GetName())


# ---------------------------------------------------------------------------
# 2. Create a segmentation node bound to the volume's geometry
# ---------------------------------------------------------------------------
segmentationNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode")
segmentationNode.CreateDefaultDisplayNodes()
segmentationNode.SetReferenceImageGeometryParameterFromVolumeNode(volumeNode)
segmentId = segmentationNode.GetSegmentation().AddEmptySegment("head")


# ---------------------------------------------------------------------------
# 3. Drive the Segment Editor programmatically
# ---------------------------------------------------------------------------
segmentEditorWidget = slicer.qMRMLSegmentEditorWidget()
# Must set the scene first, or effect plugins don't register and
# activeEffect() returns None.
segmentEditorWidget.setMRMLScene(slicer.mrmlScene)
segmentEditorNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentEditorNode")
segmentEditorWidget.setMRMLSegmentEditorNode(segmentEditorNode)
segmentEditorWidget.setSegmentationNode(segmentationNode)
segmentEditorWidget.setSourceVolumeNode(volumeNode)
segmentEditorWidget.setCurrentSegmentID(segmentId)

# 3a. Threshold: grab the head tissue (MRHead intensities run ~0-279).
log("Applying threshold...")
segmentEditorWidget.setActiveEffectByName("Threshold")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("MinimumThreshold", "60")
effect.setParameter("MaximumThreshold", "279")
effect.self().onApply()

# 3b. Keep the largest connected island (drops background noise specks).
log("Keeping largest island...")
segmentEditorWidget.setActiveEffectByName("Islands")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("Operation", "KEEP_LARGEST_ISLAND")
effect.self().onApply()

# 3c. Median smoothing for a cleaner surface.
log("Smoothing...")
segmentEditorWidget.setActiveEffectByName("Smoothing")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("SmoothingMethod", "MEDIAN")
effect.setParameter("KernelSizeMm", "3")
effect.self().onApply()


# ---------------------------------------------------------------------------
# 4. Export a label-map volume (NIfTI)
# ---------------------------------------------------------------------------
log("Exporting label map (NIfTI)...")
labelmapNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
slicer.modules.segmentations.logic().ExportVisibleSegmentsToLabelmapNode(
    segmentationNode, labelmapNode, volumeNode)
slicer.util.saveNode(labelmapNode, os.path.join(OUTPUT_DIR, "segmentation.nii.gz"))


# ---------------------------------------------------------------------------
# 5. Export a 3D surface model (STL)
# ---------------------------------------------------------------------------
log("Exporting 3D surface model (STL)...")
segmentationNode.CreateClosedSurfaceRepresentation()
# This API wants a vtkStringArray of segment IDs, not a Python list.
import vtk
segmentIdsArray = vtk.vtkStringArray()
segmentIdsArray.InsertNextValue(segmentId)
slicer.modules.segmentations.logic().ExportSegmentsClosedSurfaceRepresentationToFiles(
    OUTPUT_DIR, segmentationNode, segmentIdsArray, "STL")


# ---------------------------------------------------------------------------
# 6. Best-effort 3D screenshot (needs a GL context; skipped cleanly if headless)
# ---------------------------------------------------------------------------
try:
    pngPath = os.path.join(OUTPUT_DIR, "screenshot.png")
    segmentationNode.GetDisplayNode().SetVisibility(True)
    lm = slicer.app.layoutManager()
    if lm is not None and lm.threeDWidget(0) is not None:
        view = lm.threeDWidget(0).threeDView()
        view.resetFocalPoint()
        view.forceRender()
        slicer.app.processEvents()
        image = slicer.modules.screencapture.logic().captureImageFromView(view, "")
        if image is not None:
            image.save(pngPath)
            log("Screenshot saved: %s" % pngPath)
    else:
        log("No 3D view available (headless) — screenshot skipped.")
except Exception as e:  # noqa
    log("Screenshot skipped: %s" % e)


log("DONE. Outputs written to: %s" % OUTPUT_DIR)
log("Files: " + ", ".join(sorted(os.listdir(OUTPUT_DIR))))

# Only auto-quit when running headless (no GUI). In the GUI Python console
# mainWindow() is not None, so we leave Slicer open for inspection.
if slicer.util.mainWindow() is None:
    slicer.app.quit()
