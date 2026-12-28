from app.db.models import StorageCell


class WarehouseGenerator:

    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height

    def generate_cells(self) -> list[StorageCell]:
        """ Генерирует список клеток склада. """
        return [
            StorageCell(x=x, y=y)
            for x in range(self.width)
            for y in range(self.height)
        ]
