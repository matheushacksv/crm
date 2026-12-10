from ninja import Schema, Status
from ninja_extra import api_controller, route

from app.common.health import check_database


class HealthOut(Schema):
    status: str
    database: str | None = None


@api_controller("/health", tags=["health"], auth=None)
class HealthController:
    @route.get("", url_name="health", response={200: HealthOut, 503: HealthOut})
    def health(self) -> Status:
        if check_database():
            return Status(200, HealthOut(status="ok", database="ok"))
        return Status(503, HealthOut(status="error", database="unavailable"))

    @route.get("/live", url_name="health-live", response=HealthOut, exclude_none=True)
    def live(self) -> HealthOut:
        return HealthOut(status="ok")
