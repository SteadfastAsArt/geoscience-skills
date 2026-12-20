#!/usr/bin/env python3
"""
Export GemPy model to various formats.

Usage:
    python export_model.py model.pkl --format vtk --output model_export
    python export_model.py model.pkl --format numpy --output lithology.npy
    python export_model.py model.pkl --format csv --output slices/
    python export_model.py model.pkl --format all --output exports/
"""

import argparse
import sys
from pathlib import Path

import numpy as np


def export_to_numpy(geo_model, sol, output_path: str) -> str:
    """
    Export lithology block as numpy array.

    Args:
        geo_model: GemPy GeoModel object
        sol: GemPy Solutions object
        output_path: Output file path (.npy)

    Returns:
        Path to created file
    """
    lith_block = sol.raw_arrays.lith_block
    resolution = geo_model.grid.regular_grid.resolution
    lith_3d = lith_block.reshape(resolution)

    output_path = Path(output_path)
    if output_path.suffix != ".npy":
        output_path = output_path.with_suffix(".npy")

    np.save(str(output_path), lith_3d)

    # Also save metadata
    meta_path = output_path.with_suffix(".meta.npz")
    np.savez(
        str(meta_path),
        extent=geo_model.grid.regular_grid.extent,
        resolution=resolution,
        surfaces=[s.name for s in geo_model.structural_frame.surfaces],
    )

    return str(output_path)


def export_to_csv(geo_model, sol, output_dir: str) -> list:
    """
    Export cross-sections as CSV files.

    Args:
        geo_model: GemPy GeoModel object
        sol: GemPy Solutions object
        output_dir: Output directory for CSV files

    Returns:
        List of created file paths
    """
    import pandas as pd

    regular = geo_model.grid.regular_grid
    shape = tuple(regular.resolution)
    centres = np.asarray(regular.values)
    lithology = np.asarray(sol.raw_arrays.lith_block)
    if centres.shape != (np.prod(shape), 3) or lithology.size != len(centres):
        raise ValueError("CSV export requires one lithology value per regular-grid cell")

    # Both arrays follow GemPy's dense XYZ order with Z varying fastest.
    # Grid extents are outer faces. Use the actual sample positions on each plane.
    centres = centres.reshape(*shape, 3)
    lithology = lithology.reshape(shape)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    created_files = []
    for axis, key in enumerate("XYZ"):
        count = shape[axis]
        for index in sorted({0, count // 2, count - 1}):
            points = centres.take(index, axis=axis).reshape(-1, 3)
            columns = {label: points[:, i] for i, label in enumerate("XYZ") if i != axis}
            columns["lithology"] = lithology.take(index, axis=axis).ravel()
            path = output_dir / f"slice_{key.lower()}_{index}.csv"
            pd.DataFrame(columns).to_csv(path, index=False)
            created_files.append(str(path))

    return created_files


def export_to_vtk(geo_model, sol, output_path: str) -> str:
    """
    Export model as VTK file for visualization.

    Args:
        geo_model: GemPy GeoModel object
        sol: GemPy Solutions object
        output_path: Output file path (.vtk or .vti)

    Returns:
        Path to created file
    """
    try:
        import pyvista as pv
    except ImportError:
        raise ImportError("PyVista required for VTK export: pip install pyvista")

    lith_block = sol.raw_arrays.lith_block
    resolution = geo_model.grid.regular_grid.resolution
    extent = geo_model.grid.regular_grid.extent

    # Create structured grid
    x = np.linspace(extent[0], extent[1], resolution[0] + 1)
    y = np.linspace(extent[2], extent[3], resolution[1] + 1)
    z = np.linspace(extent[4], extent[5], resolution[2] + 1)

    output_path = Path(output_path)
    if output_path.suffix not in [".vtk", ".vti", ".vtr"]:
        output_path = output_path.with_suffix(".vtr")
    if output_path.suffix == ".vti":
        grid = pv.ImageData(dimensions=np.asarray(resolution) + 1,
                            origin=(x[0], y[0], z[0]),
                            spacing=(x[1] - x[0], y[1] - y[0], z[1] - z[0]))
    else:
        grid = pv.RectilinearGrid(x, y, z)
    # Dense GemPy samples vary fastest along Z, VTK cells along X.
    grid.cell_data["lithology"] = np.asarray(lith_block).reshape(resolution).ravel(order="F")

    grid.save(str(output_path))
    return str(output_path)


def export_surfaces_to_obj(geo_model, sol, output_dir: str) -> list:
    """
    Export geological surfaces as OBJ mesh files.

    Args:
        geo_model: GemPy GeoModel object
        sol: GemPy Solutions object
        output_dir: Output directory for OBJ files

    Returns:
        List of created file paths
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    created_files = []

    # Check if vertices and edges exist
    if not hasattr(sol, "vertices") or sol.vertices is None:
        print("Warning: No mesh data available. Compute model with compute_mesh=True")
        return created_files

    for i, surface in enumerate(geo_model.structural_frame.surfaces):
        if i >= len(sol.vertices) or sol.vertices[i] is None:
            continue

        vertices = sol.vertices[i]
        edges = sol.edges[i]

        if len(vertices) == 0:
            continue

        path = output_dir / f"{surface.name}.obj"
        with open(path, "w") as f:
            f.write(f"# Surface: {surface.name}\n")

            # Write vertices
            for v in vertices:
                f.write(f"v {v[0]} {v[1]} {v[2]}\n")

            # Write faces (OBJ uses 1-indexed)
            for e in edges:
                f.write(f"f {e[0]+1} {e[1]+1} {e[2]+1}\n")

        created_files.append(str(path))

    return created_files


def load_model(model_path: str):
    """
    Load a saved GemPy model.

    Args:
        model_path: Path to saved model (.pkl or directory)

    Returns:
        Tuple of (geo_model, solutions)
    """
    import gempy as gp

    path = Path(model_path)

    if path.is_dir():
        geo_model = gp.load_model(str(path))
    elif path.suffix == ".pkl":
        import pickle

        with path.open("rb") as f:
            data = pickle.load(f)
        if isinstance(data, tuple):
            return data
        geo_model = data
    else:
        raise ValueError(f"Unsupported file format: {path.suffix}")

    # Legacy GemPy requires explicit setup. Current models carry their options.
    if hasattr(gp, "set_interpolator"):
        gp.set_interpolator(geo_model)
    return geo_model, gp.compute_model(geo_model)


def main():
    parser = argparse.ArgumentParser(
        description="Export GemPy model to various formats"
    )
    parser.add_argument("model", help="Path to saved GemPy model (.pkl or directory)")
    parser.add_argument(
        "-f",
        "--format",
        choices=["numpy", "csv", "vtk", "obj", "all"],
        default="numpy",
        help="Output format",
    )
    parser.add_argument(
        "-o", "--output", required=True, help="Output file or directory"
    )
    args = parser.parse_args()

    # Load model
    print(f"Loading model from {args.model}...")
    try:
        geo_model, sol = load_model(args.model)
    except Exception as e:
        print(f"Error loading model: {e}")
        sys.exit(1)

    print(f"Model loaded: {len(geo_model.structural_frame.surfaces)} surfaces")

    # Export based on format
    output = Path(args.output)

    if args.format == "numpy" or args.format == "all":
        out_path = output if args.format == "numpy" else output / "lithology.npy"
        result = export_to_numpy(geo_model, sol, str(out_path))
        print(f"Created: {result}")

    if args.format == "csv" or args.format == "all":
        out_dir = output if args.format == "csv" else output / "csv"
        results = export_to_csv(geo_model, sol, str(out_dir))
        print(f"Created {len(results)} CSV files in {out_dir}")

    if args.format == "vtk" or args.format == "all":
        out_path = output if args.format == "vtk" else output / "model.vtr"
        try:
            result = export_to_vtk(geo_model, sol, str(out_path))
            print(f"Created: {result}")
        except ImportError as e:
            print(f"Skipping VTK export: {e}")

    if args.format == "obj" or args.format == "all":
        out_dir = output if args.format == "obj" else output / "surfaces"
        results = export_surfaces_to_obj(geo_model, sol, str(out_dir))
        if results:
            print(f"Created {len(results)} OBJ files in {out_dir}")
        else:
            print("No surface meshes exported (compute with compute_mesh=True)")

    print("\nExport complete.")


if __name__ == "__main__":
    main()
