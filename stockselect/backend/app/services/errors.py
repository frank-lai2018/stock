"""service 要回報給使用者的錯誤。"""


class ServiceError(Exception):
    """由 main.py 轉成和 HTTPException 相同的回應，service 就不必依賴 FastAPI。"""

    def __init__(self, status, detail):
        super().__init__(detail)
        self.status, self.detail = status, detail
