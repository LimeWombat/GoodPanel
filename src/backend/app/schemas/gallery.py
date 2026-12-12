# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/schemas/gallery.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
class Base64UploadRequest(BaseModel):
    base64_data: str = Field(..., description='Data URI or base64 image data')
    title: Optional[str] = Field(None, description='Optional label / title for the image')
    pool_id: Optional[str] = Field(None, description='Optional pool ID')
class PresetItemResponse(BaseModel):
    id: str
    name: str
    filename: str
    url: str
    is_default: bool
    size_bytes: Optional[int] = None
    created_at: int
class LogoItemResponse(BaseModel):
    id: str
    name: str
    filename: Optional[str] = None
    category: str
    icon: str
    is_builtin: bool
    url: str
    size_bytes: Optional[int] = None
    created_at: Optional[int] = None
class CoverItemResponse(BaseModel):
    id: str
    filename: str
    url: str
    pool_id: Optional[str] = None
    size_bytes: int
    created_at: int
class CoverPoolResponse(BaseModel):
    id: str
    name: str
    category: str
    covers: List[str] = []
    description: Optional[str] = None
class DeleteResponse(BaseModel):
    status: str
    deleted: str
class PoolsUpdateRequest(BaseModel):
    pools: List[Dict[str, Any]] = Field(..., description='List of pool objects')
class HomerTemplateResponse(BaseModel):
    id: int
    name: str
    filename: str
    url: str
class HomerProductItem(BaseModel):
    category_type: Optional[str] = None
    game_name: str
    display_title: str
    category_title: str
    banner_url: Optional[str] = ''
    region: Optional[str] = None
    region_label: Optional[str] = None
    platform: Optional[str] = None
    lot_count: int
    current_image_url: str
    has_homer_card: bool
class HomerGenerateSingleRequest(BaseModel):
    category_type: Optional[str] = None
    game_name: str
    region: Optional[str] = None
    template_idx: Optional[int] = None
    custom_banner_url: Optional[str] = None
class HomerGenerateBatchRequest(BaseModel):
    category_filter: Optional[str] = None
    only_missing: bool = False
class HomerGenerateResponse(BaseModel):
    status: str
    game_name: Optional[str] = None
    category_type: Optional[str] = None
    cover_url: Optional[str] = None
    template_name: Optional[str] = None
    file_size_kb: Optional[int] = None
    lots_updated: Optional[int] = None
    total_generated: Optional[int] = None
    message: Optional[str] = None