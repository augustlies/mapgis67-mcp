from __future__ import annotations

import pytest

from mapgis_mcp.errors import MapGISError
from mapgis_mcp.path_policy import validate_workspace_directory


def test_validate_workspace_directory(tmp_path, monkeypatch):
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    target = tmp_path / "new" / "nested"
    assert validate_workspace_directory(str(target)) == target.resolve()
    with pytest.raises(MapGISError) as exc:
        validate_workspace_directory(str(tmp_path.parent / "outside"))
    assert exc.value.code == "ERR_PATH_OUT_OF_WORKSPACE"
    with pytest.raises(MapGISError):
        validate_workspace_directory("relative/output")


def test_project_clip_rejects_output_directory_outside_workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    from mapgis_mcp.analysis import project_clip

    with pytest.raises(MapGISError) as exc:
        project_clip(tmp_path / "does-not-exist.mpj", [[0, 0], [1, 0], [1, 1]], tmp_path.parent)
    assert exc.value.code == "ERR_PATH_OUT_OF_WORKSPACE"


def test_edge_match_apply_rejects_output_directory_outside_workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("MAPGIS_MCP_WORKSPACES", str(tmp_path))
    from mapgis_mcp.edge_match import edge_match

    with pytest.raises(MapGISError) as exc:
        edge_match(["missing-a.wl", "missing-b.wl"], 1, tmp_path.parent, mode="apply")
    assert exc.value.code == "ERR_PATH_OUT_OF_WORKSPACE"
