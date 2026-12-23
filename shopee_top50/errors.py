"""Exceptions that stop a collection run or mark a product page for review."""


class StopCollection(Exception):
    pass


class AccessBlocked(StopCollection):
    """Shopee refused access: stop collecting, but leave the page open for the user."""


class ProductPageIssue(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
