from app.ai.service import register_schema
from app.lothal.models import IsGoodForMeType

def register_all_schemas():
    """Register all Pydantic models for the generic AI endpoint."""
    register_schema("IsGoodForMeType", IsGoodForMeType)
    # Add more models here as they are created
