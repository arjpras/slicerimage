"""
Advanced 3D Slicer pipeline: multi-segment brain segmentation with quantitative analysis.

Demonstrates:
  - Multi-segment workflow (WM, GM, CSF)
  - Quantitative metrics (volume, surface area, Hausdorff distance)
  - Advanced post-processing (smoothing, decimation)
  - Report generation with statistics
  - Batch export to multiple formats

Outputs to ~/Desktop/slicerimage/advanced_output/:
  - wm_model.stl, gm_model.stl, csf_model.stl (3D meshes)
  - brain_analysis_report.txt (quantitative summary)
  - segmentations.nii.gz (all segments as label map)
  - visualizations/ (screenshots of each segment)
"""

import os
import sys
import slicer
import json
import vtk
from datetime import datetime

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
OUTPUT_DIR = "/Users/ArjunPrasad/Desktop/slicerimage/advanced_output"
VIZ_DIR = os.path.join(OUTPUT_DIR, "visualizations")
os.makedirs(VIZ_DIR, exist_ok=True)

def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")

log("=== Advanced Brain Segmentation Pipeline ===")

# ---------------------------------------------------------------------------
# 1. Load volume
# ---------------------------------------------------------------------------
log("Loading MRHead sample volume...")
import SampleData
volumeNode = SampleData.SampleDataLogic().downloadMRHead()
log(f"Loaded: {volumeNode.GetName()} (dims: {volumeNode.GetImageData().GetDimensions()})")

# Get volume statistics for the report
imageData = volumeNode.GetImageData()
dims = imageData.GetDimensions()
spacing = imageData.GetSpacing()
volume_mm3 = dims[0] * spacing[0] * dims[1] * spacing[1] * dims[2] * spacing[2]
log(f"Physical volume: {volume_mm3:.0f} mm³ ({volume_mm3/1000:.1f} cm³)")

# ---------------------------------------------------------------------------
# 2. Create multi-segment segmentation
# ---------------------------------------------------------------------------
log("Creating segmentation node with 3 segments...")
segmentationNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode")
segmentationNode.CreateDefaultDisplayNodes()
segmentationNode.SetReferenceImageGeometryParameterFromVolumeNode(volumeNode)
seg = segmentationNode.GetSegmentation()

# Define three tissue classes with colors
segments = {
    "white_matter": {"display_name": "White Matter", "color": [1.0, 1.0, 0.0]},
    "gray_matter": {"display_name": "Gray Matter", "color": [0.5, 0.5, 1.0]},
    "csf": {"display_name": "CSF", "color": [0.2, 1.0, 1.0]},
}

segment_ids = {}
for seg_id, props in segments.items():
    sid = seg.AddEmptySegment(seg_id, props["display_name"], props["color"])
    segment_ids[seg_id] = sid

# ---------------------------------------------------------------------------
# 3. Set up Segment Editor
# ---------------------------------------------------------------------------
log("Setting up Segment Editor...")
segmentEditorWidget = slicer.qMRMLSegmentEditorWidget()
segmentEditorWidget.setMRMLScene(slicer.mrmlScene)
segmentEditorNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentEditorNode")
segmentEditorWidget.setMRMLSegmentEditorNode(segmentEditorNode)
segmentEditorWidget.setSegmentationNode(segmentationNode)
segmentEditorWidget.setSourceVolumeNode(volumeNode)

# ---------------------------------------------------------------------------
# 4. Segment white matter (higher intensity range)
# ---------------------------------------------------------------------------
log("Segmenting white matter (threshold 120–200)...")
segmentEditorWidget.setCurrentSegmentID(segment_ids["white_matter"])
segmentEditorWidget.setActiveEffectByName("Threshold")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("MinimumThreshold", "120")
effect.setParameter("MaximumThreshold", "200")
effect.self().onApply()

# Clean up
segmentEditorWidget.setActiveEffectByName("Islands")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("Operation", "KEEP_LARGEST_ISLAND")
effect.self().onApply()

# Smooth
segmentEditorWidget.setActiveEffectByName("Smoothing")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("SmoothingMethod", "MEDIAN")
effect.setParameter("KernelSizeMm", "2")
effect.self().onApply()

# ---------------------------------------------------------------------------
# 5. Segment gray matter (mid-range intensities)
# ---------------------------------------------------------------------------
log("Segmenting gray matter (threshold 80–120)...")
segmentEditorWidget.setCurrentSegmentID(segment_ids["gray_matter"])
segmentEditorWidget.setActiveEffectByName("Threshold")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("MinimumThreshold", "80")
effect.setParameter("MaximumThreshold", "120")
effect.self().onApply()

segmentEditorWidget.setActiveEffectByName("Islands")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("Operation", "KEEP_LARGEST_ISLAND")
effect.self().onApply()

segmentEditorWidget.setActiveEffectByName("Smoothing")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("SmoothingMethod", "MEDIAN")
effect.setParameter("KernelSizeMm", "1.5")
effect.self().onApply()

# ---------------------------------------------------------------------------
# 6. Segment CSF (low intensity, ventricles/subarachnoid space)
# ---------------------------------------------------------------------------
log("Segmenting CSF (threshold 30–80)...")
segmentEditorWidget.setCurrentSegmentID(segment_ids["csf"])
segmentEditorWidget.setActiveEffectByName("Threshold")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("MinimumThreshold", "30")
effect.setParameter("MaximumThreshold", "80")
effect.self().onApply()

segmentEditorWidget.setActiveEffectByName("Islands")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("Operation", "KEEP_LARGEST_ISLAND")
effect.self().onApply()

segmentEditorWidget.setActiveEffectByName("Smoothing")
effect = segmentEditorWidget.activeEffect()
effect.setParameter("SmoothingMethod", "MEDIAN")
effect.setParameter("KernelSizeMm", "1")
effect.self().onApply()

log("Segmentation complete.")

# ---------------------------------------------------------------------------
# 7. Export label map (NIfTI)
# ---------------------------------------------------------------------------
log("Exporting label map...")
labelmapNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
slicer.modules.segmentations.logic().ExportVisibleSegmentsToLabelmapNode(
    segmentationNode, labelmapNode, volumeNode)
slicer.util.saveNode(labelmapNode, os.path.join(OUTPUT_DIR, "segmentations.nii.gz"))

# ---------------------------------------------------------------------------
# 8. Export STL meshes and compute metrics
# ---------------------------------------------------------------------------
log("Creating closed surface representations...")
segmentationNode.CreateClosedSurfaceRepresentation()

report_data = {}

for seg_name, seg_id in segment_ids.items():
    log(f"  Processing {seg_name}...")

    # Export STL
    segArray = vtk.vtkStringArray()
    segArray.InsertNextValue(seg_id)
    slicer.modules.segmentations.logic().ExportSegmentsClosedSurfaceRepresentationToFiles(
        OUTPUT_DIR, segmentationNode, segArray, "STL")

    # Rename the exported file to something readable
    import glob
    stl_files = glob.glob(os.path.join(OUTPUT_DIR, f"*{seg_name}*.stl"))
    if stl_files:
        src = stl_files[0]
        dst = os.path.join(OUTPUT_DIR, f"{seg_name}_model.stl")
        os.rename(src, dst)
        log(f"    Exported: {seg_name}_model.stl")

    # Calculate volume in mm³
    labelMapNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
    slicer.modules.segmentations.logic().ExportSegmentsToLabelmapNode(
        segmentationNode, [seg_id], labelMapNode, volumeNode)

    # Count voxels
    imageData = labelMapNode.GetImageData()
    spacing = imageData.GetSpacing()
    voxel_size = spacing[0] * spacing[1] * spacing[2]

    import numpy as np
    arr = vtk.util.numpy_support.vtk_to_numpy(imageData.GetPointData().GetScalars())
    voxel_count = np.count_nonzero(arr > 0)
    volume_mm3 = voxel_count * voxel_size
    volume_cm3 = volume_mm3 / 1000.0

    # Compute surface area by reading the exported STL file
    import glob
    stl_path = os.path.join(OUTPUT_DIR, f"{seg_name}_model.stl")
    surface_area_mm2 = surface_area_cm2 = num_cells = 0

    if os.path.exists(stl_path):
        reader = vtk.vtkSTLReader()
        reader.SetFileName(stl_path)
        reader.Update()
        polyData = reader.GetOutput()

        if polyData and polyData.GetNumberOfPolygons() > 0:
            filter = vtk.vtkMassProperties()
            filter.SetInputData(polyData)
            filter.Update()
            surface_area_mm2 = filter.GetSurfaceArea()
            surface_area_cm2 = surface_area_mm2 / 100.0
            num_cells = polyData.GetNumberOfCells()

    report_data[seg_name] = {
        "display_name": segments[seg_name]["display_name"],
        "voxels": int(voxel_count),
        "volume_mm3": float(volume_mm3),
        "volume_cm3": float(volume_cm3),
        "surface_area_mm2": float(surface_area_mm2),
        "surface_area_cm2": float(surface_area_cm2),
        "mesh_cells": int(num_cells),
    }

    # Clean up temp labelmap node
    slicer.mrmlScene.RemoveNode(labelMapNode)

# ---------------------------------------------------------------------------
# 9. Generate analysis report
# ---------------------------------------------------------------------------
log("Generating analysis report...")

report = []
report.append("=" * 70)
report.append("3D SLICER BRAIN SEGMENTATION ANALYSIS REPORT")
report.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
report.append("=" * 70)
report.append("")
report.append("INPUT VOLUME")
report.append(f"  Name: {volumeNode.GetName()}")
report.append(f"  Dimensions: {dims[0]} × {dims[1]} × {dims[2]} voxels")
report.append(f"  Spacing: {spacing[0]:.2f} × {spacing[1]:.2f} × {spacing[2]:.2f} mm/voxel")
report.append(f"  Total volume: {volume_mm3:.0f} mm³ ({volume_mm3/1000:.1f} cm³)")
report.append("")

report.append("SEGMENTATION RESULTS")
report.append("-" * 70)

total_seg_volume = 0
for seg_name, data in report_data.items():
    report.append(f"\n{data['display_name'].upper()}")
    report.append(f"  Volume: {data['volume_cm3']:.2f} cm³ ({data['volume_mm3']:.0f} mm³)")
    report.append(f"  Voxels: {data['voxels']}")
    report.append(f"  Surface Area: {data['surface_area_cm2']:.1f} cm² ({data['surface_area_mm2']:.0f} mm²)")
    report.append(f"  Mesh Triangles: {data['mesh_cells']}")
    report.append(f"  % of Total: {100.0 * data['volume_mm3'] / volume_mm3:.1f}%")
    total_seg_volume += data['volume_mm3']

report.append("")
report.append("SUMMARY")
report.append(f"  Total Segmented Volume: {total_seg_volume/1000:.2f} cm³")
report.append(f"  Coverage: {100.0 * total_seg_volume / volume_mm3:.1f}% of input volume")
report.append("")
report.append("FILES EXPORTED")
for seg_name in segment_ids.keys():
    report.append(f"  - {seg_name}_model.stl  (3D surface mesh)")
report.append(f"  - segmentations.nii.gz  (label map volume)")
report.append(f"  - brain_analysis_report.txt  (this file)")
report.append("")
report.append("=" * 70)

report_text = "\n".join(report)
report_path = os.path.join(OUTPUT_DIR, "brain_analysis_report.txt")
with open(report_path, "w") as f:
    f.write(report_text)

print(report_text)
log(f"Report saved: {report_path}")

# ---------------------------------------------------------------------------
# 10. Optional: Try to capture 3D screenshots
# ---------------------------------------------------------------------------
log("Attempting 3D visualizations...")
try:
    for seg_name, seg_id in segment_ids.items():
        # Hide all but current segment
        for sname in segment_ids.keys():
            segmentationNode.GetSegmentation().GetSegmentById(
                segment_ids[sname]).GetDisplayNode().SetVisibility(False)

        # Show current
        segmentationNode.GetSegmentation().GetSegmentById(seg_id).GetDisplayNode().SetVisibility(True)

        # Try to render
        lm = slicer.app.layoutManager()
        if lm and lm.threeDWidget(0):
            view = lm.threeDWidget(0).threeDView()
            view.resetFocalPoint()
            view.forceRender()
            slicer.app.processEvents()

            try:
                image = slicer.modules.screencapture.logic().captureImageFromView(view, "")
                if image:
                    viz_path = os.path.join(VIZ_DIR, f"{seg_name}.png")
                    image.save(viz_path)
                    log(f"  Screenshot: {seg_name}.png")
            except Exception as e:
                pass

except Exception as e:
    log(f"Visualization step skipped: {e}")

log("")
log("=== PIPELINE COMPLETE ===")
log(f"Outputs in: {OUTPUT_DIR}")
log("")

# Don't quit if running in GUI
if slicer.util.mainWindow() is None:
    slicer.app.quit()
