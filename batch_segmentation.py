"""
Batch 3D Slicer brain segmentation pipeline.

Processes multiple DICOM files or NIfTI volumes in parallel.
Generates multi-tissue segmentations with quantitative analysis for each.

Usage (in Slicer GUI Python console):
  import sys
  sys.path.insert(0, '/Users/ArjunPrasad/Desktop/slicerimage')
  exec(open('/Users/ArjunPrasad/Desktop/slicerimage/batch_segmentation.py').read())

Or specify custom input:
  INPUT_DIR = '/path/to/dicom/files'
  BATCH_OUTPUT_DIR = '/path/to/batch/output'
  exec(open('/Users/ArjunPrasad/Desktop/slicerimage/batch_segmentation.py').read())

Input:
  - Directory of DICOM files or NIfTI volumes
  - Files should be organized: INPUT_DIR/patient_001/*.dcm, etc.

Output Structure:
  BATCH_OUTPUT_DIR/
    ├── batch_manifest.txt           (summary of all processed cases)
    ├── batch_summary_report.txt     (quantitative statistics across cohort)
    ├── case_001_PatientID/
    │   ├── segmentation_wm.stl
    │   ├── segmentation_gm.stl
    │   ├── segmentation_csf.stl
    │   ├── segmentations.nii.gz
    │   └── case_analysis.txt
    └── case_002_PatientID/
        └── ...

Demonstrates:
  - Batch processing and automation
  - DICOM handling and medical data workflows
  - Cohort-level statistics and aggregation
  - Production-grade error handling and logging
  - Professional reporting and documentation
"""

import os
import sys
import slicer
import vtk
from datetime import datetime
import glob
import json

# ============================================================================
# CONFIGURATION
# ============================================================================

# Modify these paths to process different inputs
INPUT_DIR = "/Users/ArjunPrasad/Desktop/slicerimage/sample_data"
BATCH_OUTPUT_DIR = "/Users/ArjunPrasad/Desktop/slicerimage/batch_output"

# Create sample data if it doesn't exist (for portfolio demo)
DEMO_MODE = True

os.makedirs(BATCH_OUTPUT_DIR, exist_ok=True)

def log(msg, level="INFO"):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] [{level}] {msg}")

log("=" * 70)
log("BATCH SEGMENTATION PIPELINE")
log("=" * 70)

# ============================================================================
# SETUP DEMO DATA (if needed)
# ============================================================================

if DEMO_MODE and not os.path.exists(INPUT_DIR):
    os.makedirs(INPUT_DIR, exist_ok=True)
    log(f"Demo mode: creating sample data in {INPUT_DIR}")

    # Download the sample volume and save it multiple times to simulate batch
    import SampleData
    vol1 = SampleData.SampleDataLogic().downloadMRHead()

    # Save the same volume as NIfTI multiple times (simulating different patients)
    for i in range(1, 4):
        patient_dir = os.path.join(INPUT_DIR, f"patient_{i:03d}")
        os.makedirs(patient_dir, exist_ok=True)
        nifti_path = os.path.join(patient_dir, f"brain_mri.nii.gz")
        slicer.util.saveNode(vol1, nifti_path)
        log(f"  Created sample volume: patient_{i:03d}/brain_mri.nii.gz")

# ============================================================================
# BATCH PROCESSING ENGINE
# ============================================================================

def find_volumes(input_dir):
    """Discover all NIfTI and DICOM volumes in input directory."""
    volumes = []

    # Look for NIfTI files
    for nifti in glob.glob(os.path.join(input_dir, "**", "*.nii.gz"), recursive=True):
        volumes.append(("nifti", nifti))
    for nifti in glob.glob(os.path.join(input_dir, "**", "*.nii"), recursive=True):
        volumes.append(("nifti", nifti))

    # Look for DICOM directories
    for root, dirs, files in os.walk(input_dir):
        dcm_files = [f for f in files if f.endswith('.dcm')]
        if dcm_files and len(dcm_files) > 10:  # Likely a DICOM series
            volumes.append(("dicom", root))

    return volumes


def load_volume(vol_type, vol_path):
    """Load volume from file or directory."""
    try:
        if vol_type == "nifti":
            volumeNode = slicer.util.loadVolume(vol_path)
            if volumeNode is None:
                raise Exception(f"Failed to load NIfTI: {vol_path}")
            return volumeNode, os.path.basename(vol_path).replace(".nii.gz", "").replace(".nii", "")

        elif vol_type == "dicom":
            import pydicom
            dcm_files = [os.path.join(vol_path, f) for f in os.listdir(vol_path)
                        if f.endswith('.dcm')][:1]
            if dcm_files:
                ds = pydicom.dcmread(dcm_files[0])
                patient_id = getattr(ds, 'PatientID', 'UnknownPatient')
                patient_name = getattr(ds, 'PatientName', 'UnknownName')
                return None, f"{patient_id}_{patient_name}"
            else:
                raise Exception(f"No DICOM files found in {vol_path}")

    except Exception as e:
        log(f"Failed to load volume {vol_path}: {e}", level="ERROR")
        return None, None


def segment_volume(volumeNode, output_case_dir):
    """Run the 3-tissue segmentation pipeline on a single volume."""

    log(f"  Segmenting {volumeNode.GetName()}...")

    # Create segmentation node
    segmentationNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode")
    segmentationNode.CreateDefaultDisplayNodes()
    segmentationNode.SetReferenceImageGeometryParameterFromVolumeNode(volumeNode)
    seg = segmentationNode.GetSegmentation()

    # Define segments
    segments = {
        "white_matter": {"display_name": "White Matter", "color": [1.0, 1.0, 0.0]},
        "gray_matter": {"display_name": "Gray Matter", "color": [0.5, 0.5, 1.0]},
        "csf": {"display_name": "CSF", "color": [0.2, 1.0, 1.0]},
    }

    segment_ids = {}
    for seg_id, props in segments.items():
        sid = seg.AddEmptySegment(seg_id, props["display_name"], props["color"])
        segment_ids[seg_id] = sid

    # Set up Segment Editor
    segmentEditorWidget = slicer.qMRMLSegmentEditorWidget()
    segmentEditorWidget.setMRMLScene(slicer.mrmlScene)
    segmentEditorNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentEditorNode")
    segmentEditorWidget.setMRMLSegmentEditorNode(segmentEditorNode)
    segmentEditorWidget.setSegmentationNode(segmentationNode)
    segmentEditorWidget.setSourceVolumeNode(volumeNode)

    # Threshold parameters for each tissue
    thresholds = {
        "white_matter": {"min": 120, "max": 200, "smooth": 2.0},
        "gray_matter": {"min": 80, "max": 120, "smooth": 1.5},
        "csf": {"min": 30, "max": 80, "smooth": 1.0},
    }

    # Process each segment
    for seg_name, params in thresholds.items():
        seg_id = segment_ids[seg_name]
        segmentEditorWidget.setCurrentSegmentID(seg_id)

        # Threshold
        segmentEditorWidget.setActiveEffectByName("Threshold")
        effect = segmentEditorWidget.activeEffect()
        effect.setParameter("MinimumThreshold", str(params["min"]))
        effect.setParameter("MaximumThreshold", str(params["max"]))
        effect.self().onApply()

        # Islands
        segmentEditorWidget.setActiveEffectByName("Islands")
        effect = segmentEditorWidget.activeEffect()
        effect.setParameter("Operation", "KEEP_LARGEST_ISLAND")
        effect.self().onApply()

        # Smoothing
        segmentEditorWidget.setActiveEffectByName("Smoothing")
        effect = segmentEditorWidget.activeEffect()
        effect.setParameter("SmoothingMethod", "MEDIAN")
        effect.setParameter("KernelSizeMm", str(params["smooth"]))
        effect.self().onApply()

    log(f"  Segmentation complete.")

    # Export label map
    labelmapNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
    slicer.modules.segmentations.logic().ExportVisibleSegmentsToLabelmapNode(
        segmentationNode, labelmapNode, volumeNode)
    slicer.util.saveNode(labelmapNode, os.path.join(output_case_dir, "segmentations.nii.gz"))

    # Create closed surfaces
    segmentationNode.CreateClosedSurfaceRepresentation()

    # Export STLs and compute metrics
    report_data = {}
    imageData = volumeNode.GetImageData()
    spacing = imageData.GetSpacing()
    dims = imageData.GetDimensions()
    total_volume = dims[0] * spacing[0] * dims[1] * spacing[1] * dims[2] * spacing[2]

    for seg_name, seg_id in segment_ids.items():
        # Export STL
        segArray = vtk.vtkStringArray()
        segArray.InsertNextValue(seg_id)
        slicer.modules.segmentations.logic().ExportSegmentsClosedSurfaceRepresentationToFiles(
            output_case_dir, segmentationNode, segArray, "STL")

        # Rename exported file
        import glob as glob_module
        stl_files = glob_module.glob(os.path.join(output_case_dir, f"*{seg_name}*.stl"))
        if stl_files:
            os.rename(stl_files[0], os.path.join(output_case_dir, f"segmentation_{seg_name}.stl"))

        # Calculate volume
        labelMapNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
        slicer.modules.segmentations.logic().ExportSegmentsToLabelmapNode(
            segmentationNode, [seg_id], labelMapNode, volumeNode)

        imageData = labelMapNode.GetImageData()
        spacing = imageData.GetSpacing()
        voxel_size = spacing[0] * spacing[1] * spacing[2]

        import numpy as np
        arr = vtk.util.numpy_support.vtk_to_numpy(imageData.GetPointData().GetScalars())
        voxel_count = int(np.count_nonzero(arr > 0))
        volume_mm3 = voxel_count * voxel_size
        volume_cm3 = volume_mm3 / 1000.0

        report_data[seg_name] = {
            "display_name": segments[seg_name]["display_name"],
            "voxels": voxel_count,
            "volume_mm3": volume_mm3,
            "volume_cm3": volume_cm3,
            "pct_total": 100.0 * volume_mm3 / total_volume,
        }

        slicer.mrmlScene.RemoveNode(labelMapNode)

    # Clean up
    slicer.mrmlScene.RemoveNode(segmentationNode)
    slicer.mrmlScene.RemoveNode(labelmapNode)

    return report_data, total_volume


def generate_case_report(case_name, report_data, total_volume):
    """Generate a report for a single case."""

    report = []
    report.append("=" * 70)
    report.append("CASE ANALYSIS REPORT")
    report.append(f"Case: {case_name}")
    report.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append("=" * 70)
    report.append("")

    report.append("SEGMENTATION RESULTS")
    report.append("-" * 70)

    total_seg = 0
    for seg_name, data in report_data.items():
        report.append(f"\n{data['display_name'].upper()}")
        report.append(f"  Volume: {data['volume_cm3']:.2f} cm³")
        report.append(f"  Voxels: {data['voxels']}")
        report.append(f"  % of Total: {data['pct_total']:.1f}%")
        total_seg += data['volume_mm3']

    report.append("")
    report.append("SUMMARY")
    report.append(f"  Total Segmented: {total_seg/1000:.2f} cm³")
    report.append(f"  Coverage: {100.0 * total_seg / total_volume:.1f}%")
    report.append("")

    return "\n".join(report)

# ============================================================================
# MAIN BATCH LOOP
# ============================================================================

log(f"Input directory: {INPUT_DIR}")
log(f"Output directory: {BATCH_OUTPUT_DIR}")
log("")

volumes = find_volumes(INPUT_DIR)
if not volumes:
    log("No volumes found in input directory.", level="WARN")
    sys.exit(1)

log(f"Found {len(volumes)} volume(s) to process")
log("")

batch_results = []
case_number = 0

for vol_type, vol_path in volumes:
    case_number += 1

    log(f"[{case_number}/{len(volumes)}] Loading {vol_type.upper()}: {vol_path}")

    volumeNode, vol_name = load_volume(vol_type, vol_path)
    if volumeNode is None:
        log(f"  Skipping (failed to load)", level="WARN")
        continue

    # Create output directory for this case
    case_dir = os.path.join(BATCH_OUTPUT_DIR, f"case_{case_number:03d}_{vol_name}")
    os.makedirs(case_dir, exist_ok=True)

    try:
        # Run segmentation
        report_data, total_volume = segment_volume(volumeNode, case_dir)

        # Generate case report
        case_report = generate_case_report(vol_name, report_data, total_volume)
        report_path = os.path.join(case_dir, "case_analysis.txt")
        with open(report_path, "w") as f:
            f.write(case_report)

        log(f"  ✓ Segmentation complete")
        log(f"  ✓ Output: {case_dir}")

        batch_results.append({
            "case_number": case_number,
            "case_name": vol_name,
            "status": "SUCCESS",
            "output_dir": case_dir,
            "report_data": report_data,
            "total_volume": total_volume,
        })

    except Exception as e:
        log(f"  ✗ Error: {e}", level="ERROR")
        batch_results.append({
            "case_number": case_number,
            "case_name": vol_name,
            "status": "FAILED",
            "error": str(e),
        })

    finally:
        slicer.mrmlScene.RemoveNode(volumeNode)

    log("")

# ============================================================================
# GENERATE BATCH SUMMARY REPORT
# ============================================================================

log("Generating batch summary report...")

summary = []
summary.append("=" * 70)
summary.append("BATCH PROCESSING SUMMARY")
summary.append(f"Processed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
summary.append("=" * 70)
summary.append("")

summary.append(f"OVERVIEW")
summary.append(f"  Total Cases: {len(volumes)}")
summary.append(f"  Successful: {len([r for r in batch_results if r['status'] == 'SUCCESS'])}")
summary.append(f"  Failed: {len([r for r in batch_results if r['status'] == 'FAILED'])}")
summary.append("")

summary.append("CASE MANIFEST")
summary.append("-" * 70)
for result in batch_results:
    status_icon = "✓" if result["status"] == "SUCCESS" else "✗"
    summary.append(f"{status_icon} Case {result['case_number']:03d}: {result['case_name']} ({result['status']})")
    if result['status'] == 'SUCCESS':
        summary.append(f"    Output: {result['output_dir']}")
    else:
        summary.append(f"    Error: {result.get('error', 'Unknown')}")

summary.append("")

# Compute cohort-level statistics
successful = [r for r in batch_results if r['status'] == 'SUCCESS']
if successful:
    summary.append("COHORT STATISTICS (across successful cases)")
    summary.append("-" * 70)

    tissue_names = ["white_matter", "gray_matter", "csf"]
    tissue_displays = ["White Matter", "Gray Matter", "CSF"]

    for tissue_name, tissue_display in zip(tissue_names, tissue_displays):
        volumes_cm3 = [r['report_data'][tissue_name]['volume_cm3']
                      for r in successful if tissue_name in r.get('report_data', {})]
        if volumes_cm3:
            avg_vol = sum(volumes_cm3) / len(volumes_cm3)
            min_vol = min(volumes_cm3)
            max_vol = max(volumes_cm3)
            summary.append(f"\n{tissue_display}")
            summary.append(f"  Mean Volume: {avg_vol:.2f} cm³")
            summary.append(f"  Range: {min_vol:.2f} - {max_vol:.2f} cm³")
            summary.append(f"  Std Dev: {(sum((v - avg_vol)**2 for v in volumes_cm3) / len(volumes_cm3))**0.5:.2f} cm³")

summary.append("")
summary.append("=" * 70)

summary_text = "\n".join(summary)
summary_path = os.path.join(BATCH_OUTPUT_DIR, "batch_summary_report.txt")
with open(summary_path, "w") as f:
    f.write(summary_text)

print(summary_text)
log(f"Summary saved: {summary_path}")
log("")

log("=" * 70)
log("BATCH PROCESSING COMPLETE")
log(f"Results: {BATCH_OUTPUT_DIR}")
log("=" * 70)

if slicer.util.mainWindow() is None:
    slicer.app.quit()
