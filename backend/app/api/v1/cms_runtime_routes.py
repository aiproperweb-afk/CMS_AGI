"""Phase 3 runtime CMS endpoints: pages, drafts, publishing, versions, collections, media, settings."""

from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import (
    enforce_rate_limit,
    get_cms_runtime_service,
    get_current_user,
    get_media_service,
)
from app.schemas.cms_runtime import (
    CMSCollectionItemCreateRequest,
    CMSCollectionItemResponse,
    CMSCollectionItemUpdateRequest,
    CMSGlobalSettingsResponse,
    CMSGlobalSettingsUpdateRequest,
    CMSMediaCreateRequest,
    CMSMediaResponse,
    CMSPageCreateRequest,
    CMSPageResponse,
    CMSPageUpdateRequest,
    CMSPageVersionResponse,
    CMSPublicPageResponse,
    CMSWorkspaceSummary,
)
from app.schemas.response import APIResponse
from app.services.cms_runtime_service import CMSRuntimeService
from app.services.media_service import MediaService

router = APIRouter(prefix="/cms", tags=["Phase 3 CMS Runtime"])


@router.get("/{project_id}/workspace", response_model=APIResponse[CMSWorkspaceSummary])
async def get_cms_workspace(
    project_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSWorkspaceSummary]:
    data = await service.get_workspace_summary(project_id=project_id, user=current_user)
    return APIResponse(data=data)


@router.get("/{project_id}/pages", response_model=APIResponse[list[CMSPageResponse]])
async def list_cms_pages(
    project_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[list[CMSPageResponse]]:
    pages = await service.list_pages(project_id=project_id, user=current_user)
    return APIResponse(data=pages)


@router.post(
    "/{project_id}/pages",
    response_model=APIResponse[CMSPageResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def create_cms_page(
    project_id: str,
    payload: CMSPageCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSPageResponse]:
    page = await service.create_page(project_id=project_id, payload=payload, user=current_user)
    return APIResponse(message="CMS draft page created", data=page)


@router.get("/{project_id}/pages/{page_id}", response_model=APIResponse[CMSPageResponse])
async def get_cms_page(
    project_id: str,
    page_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSPageResponse]:
    page = await service.get_page(project_id=project_id, page_id=page_id, user=current_user)
    return APIResponse(data=page)


@router.put(
    "/{project_id}/pages/{page_id}",
    response_model=APIResponse[CMSPageResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def update_cms_page_draft(
    project_id: str,
    page_id: str,
    payload: CMSPageUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSPageResponse]:
    page = await service.update_page_draft(
        project_id=project_id, page_id=page_id, payload=payload, user=current_user
    )
    return APIResponse(message="Draft saved", data=page)


@router.post(
    "/{project_id}/pages/{page_id}/publish",
    response_model=APIResponse[CMSPageResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def publish_cms_page(
    project_id: str,
    page_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSPageResponse]:
    page = await service.publish_page(project_id=project_id, page_id=page_id, user=current_user)
    return APIResponse(message="Page published", data=page)


@router.post(
    "/{project_id}/pages/{page_id}/unpublish",
    response_model=APIResponse[CMSPageResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def unpublish_cms_page(
    project_id: str,
    page_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSPageResponse]:
    page = await service.unpublish_page(project_id=project_id, page_id=page_id, user=current_user)
    return APIResponse(message="Page unpublished", data=page)


@router.get(
    "/{project_id}/pages/{page_id}/versions",
    response_model=APIResponse[list[CMSPageVersionResponse]],
)
async def list_cms_page_versions(
    project_id: str,
    page_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[list[CMSPageVersionResponse]]:
    versions = await service.list_page_versions(
        project_id=project_id, page_id=page_id, user=current_user
    )
    return APIResponse(data=versions)


@router.post(
    "/{project_id}/pages/{page_id}/versions/{version_number}/restore",
    response_model=APIResponse[CMSPageResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def restore_cms_page_version(
    project_id: str,
    page_id: str,
    version_number: int,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSPageResponse]:
    page = await service.restore_page_version(
        project_id=project_id,
        page_id=page_id,
        version_number=version_number,
        user=current_user,
    )
    return APIResponse(message=f"Restored version {version_number} to draft", data=page)


@router.get(
    "/{project_id}/public/pages",
    response_model=APIResponse[CMSPublicPageResponse],
)
async def get_public_cms_page(
    project_id: str,
    organization_id: str = Query(...),
    route: str = Query(default="/"),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSPublicPageResponse]:
    """Serve strictly published page data without exposing unpublished drafts."""
    page = await service.get_public_page(
        project_id=project_id, route=route, organization_id=organization_id
    )
    return APIResponse(data=page)


@router.get(
    "/{project_id}/collections/{collection_name}/items",
    response_model=APIResponse[list[CMSCollectionItemResponse]],
)
async def list_collection_items(
    project_id: str,
    collection_name: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[list[CMSCollectionItemResponse]]:
    items = await service.list_collection_items(
        project_id=project_id, collection_name=collection_name, user=current_user
    )
    return APIResponse(data=items)


@router.post(
    "/{project_id}/collections/{collection_name}/items",
    response_model=APIResponse[CMSCollectionItemResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def create_collection_item(
    project_id: str,
    collection_name: str,
    payload: CMSCollectionItemCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSCollectionItemResponse]:
    item = await service.create_collection_item(
        project_id=project_id,
        collection_name=collection_name,
        payload=payload,
        user=current_user,
    )
    return APIResponse(message="Collection item created", data=item)


@router.put(
    "/{project_id}/collections/{collection_name}/items/{item_id}",
    response_model=APIResponse[CMSCollectionItemResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def update_collection_item(
    project_id: str,
    collection_name: str,
    item_id: str,
    payload: CMSCollectionItemUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSCollectionItemResponse]:
    item = await service.update_collection_item(
        project_id=project_id,
        collection_name=collection_name,
        item_id=item_id,
        payload=payload,
        user=current_user,
    )
    return APIResponse(message="Collection item updated", data=item)


@router.post(
    "/{project_id}/collections/{collection_name}/items/{item_id}/publish",
    response_model=APIResponse[CMSCollectionItemResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def publish_collection_item(
    project_id: str,
    collection_name: str,
    item_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSCollectionItemResponse]:
    item = await service.publish_collection_item(
        project_id=project_id,
        collection_name=collection_name,
        item_id=item_id,
        user=current_user,
    )
    return APIResponse(message="Collection item published", data=item)


@router.delete(
    "/{project_id}/collections/{collection_name}/items/{item_id}",
    response_model=APIResponse[dict[str, bool]],
    dependencies=[Depends(enforce_rate_limit)],
)
async def delete_collection_item(
    project_id: str,
    collection_name: str,
    item_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[dict[str, bool]]:
    await service.delete_collection_item(
        project_id=project_id,
        collection_name=collection_name,
        item_id=item_id,
        user=current_user,
    )
    return APIResponse(message="Collection item deleted", data={"deleted": True})


@router.get("/{project_id}/media", response_model=APIResponse[list[CMSMediaResponse]])
async def list_cms_media(
    project_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    media_service: MediaService = Depends(get_media_service),
) -> APIResponse[list[CMSMediaResponse]]:
    items = await media_service.list_media(project_id=project_id, user=current_user)
    return APIResponse(data=items)


@router.post(
    "/{project_id}/media",
    response_model=APIResponse[CMSMediaResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def register_cms_media(
    project_id: str,
    payload: CMSMediaCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    media_service: MediaService = Depends(get_media_service),
) -> APIResponse[CMSMediaResponse]:
    item = await media_service.register_media(
        project_id=project_id, payload=payload, user=current_user
    )
    return APIResponse(message="Media metadata registered", data=item)


@router.get("/{project_id}/settings", response_model=APIResponse[CMSGlobalSettingsResponse])
async def get_cms_settings(
    project_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSGlobalSettingsResponse]:
    data = await service.get_global_settings(project_id=project_id, user=current_user)
    return APIResponse(data=data)


@router.put(
    "/{project_id}/settings",
    response_model=APIResponse[CMSGlobalSettingsResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def update_cms_settings(
    project_id: str,
    payload: CMSGlobalSettingsUpdateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: CMSRuntimeService = Depends(get_cms_runtime_service),
) -> APIResponse[CMSGlobalSettingsResponse]:
    data = await service.update_global_settings(
        project_id=project_id, payload=payload, user=current_user
    )
    return APIResponse(message="CMS settings updated", data=data)
