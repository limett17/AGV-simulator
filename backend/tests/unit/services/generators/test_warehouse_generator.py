from app.db.models import StorageCell
from app.services.generators.warehouse_generator import WarehouseGenerator


def test_generate_cells_returns_correct_amount():
    generator = WarehouseGenerator(width=2, height=3)

    cells = generator.generate_cells()

    assert len(cells) == 2*3


def test_generate_cells_returns_unique_coordinates():
    generator = WarehouseGenerator(width=2, height=3)

    cells = generator.generate_cells()

    coordinates = {(cell.x, cell.y) for cell in cells}

    assert len(cells) == len(coordinates)


def test_generate_cells_returns_correct_type():
    generator = WarehouseGenerator(width=2, height=3)

    cells = generator.generate_cells()

    assert all(isinstance(cell, StorageCell) for cell in cells)


def test_generate_cells_returns_coordinates_within_bounds():
    width = 2
    height = 3

    generator = WarehouseGenerator(width=width, height=height)
    cells = generator.generate_cells()

    for cell in cells:
        assert 0 <= cell.x < width
        assert 0 <= cell.y < height
