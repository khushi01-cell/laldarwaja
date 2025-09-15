from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, Set, List, Dict, Any

from laldarwaja import PlotAnalyzer


app = FastAPI(title="Laldarwaja Plot Analyzer API")


class AnalyzeRoadsRequest(BaseModel):
    dxf_path: str
    road_layers: Optional[Set[str]] = None
    max_roads: int = 15
    min_length_units: float = 30.0


class DXFPath(BaseModel):
    dxf_path: str


def _build_analyzer_or_400(dxf_path: str) -> PlotAnalyzer:
    try:
        import os
        if not os.path.exists(dxf_path):
            raise HTTPException(status_code=404, detail=f"DXF file not found: {dxf_path}")
        return PlotAnalyzer(dxf_path)
    except HTTPException:
        raise
    except Exception as exc:  # pragma: no cover - passes through to client
        raise HTTPException(status_code=400, detail=f"Failed to load DXF: {exc}")


@app.post("/test")
def test_analysis(body: DXFPath) -> Dict[str, Any]:
    """Test endpoint to verify calculations are working correctly"""
    try:
        analyzer = _build_analyzer_or_400(body.dxf_path)
        
        # Test basic functionality
        scale_before = analyzer.get_scale_factor()
        scale_after = analyzer.find_correct_scale_factor()
        
        original = analyzer.get_original_plots()
        final = analyzer.get_final_plots()
        pending = analyzer.calculate_pending_area()
        
        return {
            "status": "success",
            "scale_factor_before": scale_before,
            "scale_factor_after": scale_after,
            "original_plots_count": original['total_entities'],
            "final_plots_count": final['total_entities'],
            "original_total_area_sq_m": original['total_area_sq_meters'],
            "final_total_area_sq_m": final['total_area_sq_meters'],
            "pending_area_sq_m": pending['pending_area'],
            "percentage_change": pending['percentage_change']
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Test failed: {str(e)}")


@app.post("/scale/calibrate")
def calibrate_scale(body: DXFPath) -> Dict[str, Any]:
    analyzer = _build_analyzer_or_400(body.dxf_path)
    scale = analyzer.find_correct_scale_factor()
    return {"scale_factor": scale, "current_scale_factor": analyzer.scale_factor}

@app.post("/scale/current")
def get_current_scale(body: DXFPath) -> Dict[str, Any]:
    analyzer = _build_analyzer_or_400(body.dxf_path)
    return {"scale_factor": analyzer.get_scale_factor()}


@app.post("/plots/original")
def original_plots(body: DXFPath) -> Dict[str, Any]:
    analyzer = _build_analyzer_or_400(body.dxf_path)
    analyzer.find_correct_scale_factor()
    data = analyzer.get_original_plots()
    # remove non-serializable entities
    for ent in data.get("entities", []):
        if "entity" in ent:
            ent.pop("entity", None)
    return data


@app.post("/plots/final")
def final_plots(body: DXFPath) -> Dict[str, Any]:
    analyzer = _build_analyzer_or_400(body.dxf_path)
    analyzer.find_correct_scale_factor()
    data = analyzer.get_final_plots()
    for ent in data.get("entities", []):
        if "entity" in ent:
            ent.pop("entity", None)
    return data


@app.post("/report")
def report(body: DXFPath) -> Dict[str, Any]:
    analyzer = _build_analyzer_or_400(body.dxf_path)
    analyzer.find_correct_scale_factor()
    original = analyzer.get_original_plots()
    final = analyzer.get_final_plots()
    # sanitize entities
    for coll in (original.get("entities", []), final.get("entities", [])):
        for ent in coll:
            ent.pop("entity", None)
    return {"original": original, "final": final}


@app.post("/pending-area")
def pending_area(body: DXFPath) -> Dict[str, Any]:
    analyzer = _build_analyzer_or_400(body.dxf_path)
    analyzer.find_correct_scale_factor()
    return analyzer.calculate_pending_area()


@app.post("/validate/original")
def validate_original(body: DXFPath) -> Dict[str, Any]:
    analyzer = _build_analyzer_or_400(body.dxf_path)
    analyzer.find_correct_scale_factor()
    return analyzer.validate_original_plots()


@app.post("/validate/final")
def validate_final(body: DXFPath) -> Dict[str, Any]:
    analyzer = _build_analyzer_or_400(body.dxf_path)
    analyzer.find_correct_scale_factor()
    return analyzer.validate_final_plots()


@app.post("/roads/analyze")
def roads_analyze(req: AnalyzeRoadsRequest) -> List[Dict[str, Any]]:
    analyzer = _build_analyzer_or_400(req.dxf_path)
    analyzer.find_correct_scale_factor()
    results = analyzer.analyze_roads(
        road_layers=req.road_layers,
        max_roads=req.max_roads,
        min_length_units=req.min_length_units,
    )
    # Results already JSON-serializable (no ezdxf entity objects)
    return results

@app.post("/roads/debug")
def roads_debug(body: DXFPath) -> Dict[str, Any]:
    """Debug endpoint to show raw vs converted road measurements"""
    analyzer = _build_analyzer_or_400(body.dxf_path)
    analyzer.find_correct_scale_factor()
    
    # Get debug information
    road_polys, road_widths_raw = analyzer._extract_road_polylines(analyzer.ROAD_LAYERS)
    
    debug_info = {
        "scale_factor": analyzer.scale_factor,
        "road_layers": list(analyzer.ROAD_LAYERS),
        "raw_polylines_count": len(road_polys),
        "raw_widths": road_widths_raw[:10],  # First 10 widths
        "sample_roads": []
    }
    
    # Show first 3 roads as examples
    for i, (road, width) in enumerate(zip(road_polys[:3], road_widths_raw[:3])):
        raw_length = analyzer._polyline_length(road)
        length_m = analyzer.convert_to_meters(raw_length)
        width_m = analyzer.convert_to_meters(width) if width > 0 else 0.0
        
        debug_info["sample_roads"].append({
            "road_id": i + 1,
            "raw_length_units": round(raw_length, 2),
            "length_meters": round(length_m, 2),
            "raw_width_units": round(width, 2),
            "width_meters": round(width_m, 2),
            "points_count": len(road)
        })
    
    return debug_info


# Convenience: uvicorn entrypoint if needed
def create_app() -> FastAPI:
    return app


