"""Dashboard service endpoints (FastAPI prototype)."""
def get_system_status():
    return {
        "status": "OPERATIONAL",
        "lsa_status": "FROZEN_v1.0",
        "ews_mode": "RESEARCH_PROTOTYPE",
        "active_nodes": 1
    }
