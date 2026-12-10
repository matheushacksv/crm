from ninja_extra import api_controller, route


@api_controller("/health", tags=["health"], auth=None)
class HealthController:
    @route.get("", url_name="health")
    def health(self) -> dict[str, str]:
        return {"status": "ok"}
