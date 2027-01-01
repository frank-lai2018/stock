"""ServiceError 的回應要和 HTTPException 完全相同，前端不必分辨錯誤來自哪一層。"""
import unittest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app import main
from app.services.errors import ServiceError


class ServiceErrorTest(unittest.TestCase):
    def test_same_response_as_http_exception(self):
        app = FastAPI(exception_handlers=main.app.exception_handlers)
        cases = ((400, "未知型態：x"), (404, "找不到股票代號：9999"), (409, "已經在清單中"), (503, {"原因": ["資料庫忙碌", None]}))

        @app.get("/{kind}/{number}")
        def fail(kind: str, number: int):
            raise {"service": ServiceError, "http": HTTPException}[kind](*cases[number])

        client = TestClient(app)
        for number, (status, detail) in enumerate(cases):
            with self.subTest(status):
                service, http = (client.get(f"/{kind}/{number}") for kind in ("service", "http"))
                self.assertEqual((service.status_code, service.json()), (status, {"detail": detail}))
                self.assertEqual((service.content, service.headers), (http.content, http.headers))


if __name__ == "__main__":
    unittest.main()
