"""ML endpoints. Included from main.py:  app.include_router(make_router(get_conn, current_shop))"""
from . import insights


def make_router(get_conn, current_shop):
    from fastapi import APIRouter, Depends

    router = APIRouter(prefix="/ml", tags=["ml"])

    @router.get("/sales-forecast")
    def sales_forecast(shop=Depends(current_shop), conn=Depends(get_conn)):
        return insights.sales_forecast(conn, shop["id"])

    @router.get("/anomalies")
    def anomalies(shop=Depends(current_shop), conn=Depends(get_conn)):
        return insights.anomalies(conn, shop["id"])

    @router.get("/segments")
    def segments(shop=Depends(current_shop), conn=Depends(get_conn)):
        return insights.segments(conn, shop["id"])

    @router.get("/price-suggestions")
    def price_suggestions(shop=Depends(current_shop), conn=Depends(get_conn)):
        return insights.price_suggestions(conn, shop["id"])

    @router.get("/models")
    def models(shop=Depends(current_shop)):
        return insights.model_registry()

    return router
