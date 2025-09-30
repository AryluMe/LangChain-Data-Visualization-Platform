from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from typing import List

from app.visualization.engine import VisualizationResult


@dataclass(slots=True)
class ReportAsset:
    filename: str
    data: bytes
    mime_type: str


@dataclass(slots=True)
class ReportPackage:
    markdown: str
    archive_bytes: bytes
    assets: List[ReportAsset]


def build_report_package(
    markdown: str,
    visualizations: List[VisualizationResult],
) -> ReportPackage:
    assets: List[ReportAsset] = [
        ReportAsset(filename="analysis.md", data=markdown.encode("utf-8"), mime_type="text/markdown"),
    ]
    for idx, viz in enumerate(visualizations, start=1):
        if viz.csv_bytes:
            assets.append(
                ReportAsset(
                    filename=f"data_{idx}_{viz.title.replace(' ', '_')}.csv",
                    data=viz.csv_bytes,
                    mime_type="text/csv",
                )
            )
    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for asset in assets:
            zf.writestr(asset.filename, asset.data)
    return ReportPackage(markdown=markdown, archive_bytes=archive_buffer.getvalue(), assets=assets)
