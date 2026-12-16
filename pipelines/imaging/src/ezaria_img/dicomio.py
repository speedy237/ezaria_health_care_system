"""Conversion DICOM et envoi DICOMweb (STOW-RS) vers Orthanc.

- Radiographie : objet DX (For Presentation) reduit a 1024 px max pour le visualiseur ;
  les mesures sont faites a pleine resolution, jamais sur cette copie.
- Resultat : DICOM SEG binaire (highdicom) avec identification de l'algorithme
  (nom, version, empreinte des poids), visible dans OHIF.
- Espace d'identifiants separe (IssuerOfPatientID) : aucune jointure avec d'autres dossiers.
"""
from __future__ import annotations

import datetime as dt
import io
import uuid

import highdicom as hd
import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.sr.codedict import codes
from pydicom.uid import ExplicitVRLittleEndian, generate_uid
from skimage.transform import resize

DX_PRESENTATION = "1.2.840.10008.5.1.4.1.1.1.1"
ISSUER = "NLM-MONTGOMERY-CXR"
RESEARCH_NOTE = "Recherche uniquement - jeu public NLM - pas un usage clinique"
VIEW_MAX = 1024


def uid_from(name: str) -> str:
    """UID deterministe (2.25 + UUID v5) : rechargement idempotent dans Orthanc."""
    return "2.25." + str(uuid.uuid5(uuid.NAMESPACE_URL, f"ezaria:{name}").int)


def view_scale(shape: tuple[int, int]) -> float:
    return min(1.0, VIEW_MAX / max(shape))


def make_dx(case_id: str, pseudo_id: str, img: np.ndarray, maxval: int,
            pixel_spacing_mm: float, clinical: dict) -> Dataset:
    s = view_scale(img.shape)
    small = resize(img, (round(img.shape[0] * s), round(img.shape[1] * s)),
                   preserve_range=True, anti_aliasing=True)
    bits = 12 if maxval <= 4095 else 16
    small = np.clip(np.rint(small), 0, maxval).astype(np.uint16)

    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = DX_PRESENTATION
    meta.MediaStorageSOPInstanceUID = uid_from(f"{case_id}/dx")
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds = Dataset()
    ds.file_meta = meta
    ds.SOPClassUID = DX_PRESENTATION
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.StudyInstanceUID = uid_from(f"{case_id}/study")
    ds.SeriesInstanceUID = uid_from(f"{case_id}/series")
    ds.Modality = "DX"
    ds.PatientID = pseudo_id
    ds.IssuerOfPatientID = ISSUER
    ds.PatientName = f"RESEARCH^{pseudo_id}"
    sex = (clinical.get("sex") or "").strip().upper()[:1]
    ds.PatientSex = sex if sex in ("M", "F") else "O"
    ds.StudyID = case_id[:16]
    ds.AccessionNumber = ""
    ds.StudyDate = ""            # date d'examen absente de la source : non inventee
    ds.StudyTime = ""
    ds.ReferringPhysicianName = ""
    ds.StudyDescription = "NLM Montgomery CXR - recherche"
    ds.SeriesDescription = f"{case_id} (reduit {s:.3f}x pour affichage)"
    ds.SeriesNumber = 1
    ds.InstanceNumber = 1
    ds.Manufacturer = "NLM Montgomery County CXR Set (source publique)"
    ds.ImageComments = RESEARCH_NOTE
    ds.PatientIdentityRemoved = "YES"
    ds.DeidentificationMethod = "NLM public research set; pseudonyme EZARIA MC-####"
    ds.BurnedInAnnotation = "NO"
    ds.PresentationIntentType = "FOR PRESENTATION"
    ds.ImageType = ["DERIVED", "SECONDARY"]
    ds.ViewPosition = "PA"
    ds.PatientOrientation = ["R", "F"]
    # Projection : pas de repere patient 3D reel. Repere plan nominal ajoute pour que les
    # visualiseurs (OHIF/cornerstone) puissent superposer le DICOM SEG ; documente (ADR 0010).
    ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
    ds.ImagePositionPatient = [0, 0, 0]
    ds.FrameOfReferenceUID = uid_from(f"{case_id}/for")
    ds.PositionReferenceIndicator = ""
    ds.SliceThickness = 1   # nominal (projection), requis par highdicom pour le repere
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.Rows, ds.Columns = small.shape
    ds.BitsAllocated = 16
    ds.BitsStored = bits
    ds.HighBit = bits - 1
    ds.PixelRepresentation = 0
    ds.RescaleIntercept = 0
    ds.RescaleSlope = 1
    ds.RescaleType = "US"
    ds.WindowCenter = int(small.mean())
    ds.WindowWidth = int(max(small.std() * 4, 1))
    ds.PixelIntensityRelationship = "LIN"
    ds.PixelIntensityRelationshipSign = 1
    ds.LossyImageCompression = "00"
    spacing = round(pixel_spacing_mm / s, 6)
    ds.PixelSpacing = [spacing, spacing]
    ds.ImagerPixelSpacing = [spacing, spacing]
    ds.ContentDate = dt.date.today().strftime("%Y%m%d")
    ds.ContentTime = "000000"
    ds.PixelData = small.tobytes()
    return ds


def make_seg(dx: Dataset, left: np.ndarray, right: np.ndarray, *, algo_name: str,
             algo_version: str, weights_sha: str, case_id: str) -> Dataset:
    shape = (dx.Rows, dx.Columns)

    def down(m: np.ndarray) -> np.ndarray:
        return resize(m.astype(float), shape, order=0) > 0.5

    algo = hd.AlgorithmIdentificationSequence(
        name=algo_name[:64], version=algo_version[:64],
        family=codes.cid7162.ArtificialIntelligence,
        parameters={"weights_sha256": weights_sha[:64], "threshold": "0.5"},
    )
    descs = []
    cc = hd.sr.CodedConcept
    lungs = (("Poumon gauche (IA, experimental)", cc("44029006", "SCT", "Left lung")),
             ("Poumon droit (IA, experimental)", cc("3341006", "SCT", "Right lung")))
    for n, (label, code) in enumerate(lungs, 1):
        descs.append(hd.seg.SegmentDescription(
            segment_number=n, segment_label=label,
            segmented_property_category=codes.cid7150.AnatomicalStructure,
            segmented_property_type=code,
            algorithm_type=hd.seg.SegmentAlgorithmTypeValues.AUTOMATIC,
            algorithm_identification=algo,
            tracking_uid=uid_from(f"{case_id}/seg/track/{n}"),
            tracking_id=f"{case_id} {label}",
        ))
    pix = np.stack([down(left), down(right)], axis=-1)[None].astype(np.uint8)
    seg = hd.seg.Segmentation(
        source_images=[dx], pixel_array=pix,
        segmentation_type=hd.seg.SegmentationTypeValues.BINARY,
        segment_descriptions=descs,
        series_instance_uid=uid_from(f"{case_id}/seg/series"), series_number=100,
        sop_instance_uid=uid_from(f"{case_id}/seg/instance"), instance_number=1,
        manufacturer="TEVUNOR AI - EZARIA (pilote de recherche)",
        manufacturer_model_name="ezaria-imaging", software_versions=algo_version[:64],
        device_serial_number="research-0",
        series_description="Segmentation pulmonaire IA - EXPERIMENTAL, non validee",
    )
    seg.ContentDescription = RESEARCH_NOTE[:64]
    return seg


def to_bytes(ds: Dataset) -> bytes:
    buf = io.BytesIO()
    pydicom.dcmwrite(buf, ds, enforce_file_format=True)
    return buf.getvalue()


def stow(base_url: str, auth: tuple[str, str], datasets: list[Dataset]) -> dict:
    """STOW-RS multipart/related vers {base_url}/dicom-web/studies."""
    import httpx

    boundary = generate_uid().replace(".", "")
    parts = []
    for ds in datasets:
        parts.append(f"--{boundary}\r\nContent-Type: application/dicom\r\n\r\n".encode())
        parts.append(to_bytes(ds))
        parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    r = httpx.post(f"{base_url}/dicom-web/studies", content=b"".join(parts), auth=auth,
                   headers={"Content-Type": f'multipart/related; type="application/dicom"; '
                                            f"boundary={boundary}",
                            "Accept": "application/dicom+json"}, timeout=120)
    r.raise_for_status()
    body = r.json()
    failed = body.get("00081198", {}).get("Value", [])
    return {"status": r.status_code, "stored": len(datasets) - len(failed), "failed": len(failed)}
