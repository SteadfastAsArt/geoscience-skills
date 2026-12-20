---
name: pylops
description: >-
  Build matrix-free linear operators, verify adjoints and solve inverse problems
  with PyLops. Use for deconvolution, regularization and sparse recovery.
license: MIT
metadata:
  version: "1.0.3"
  author: Geoscience Skills
  tags: '["Linear Operators", "Inverse Problems", "Deconvolution", "Signal Processing"]'
  dependencies: '["pylops>=2.0.0", "numpy", "scipy", "matplotlib"]'
  complements: '["devito", "simpeg", "segyio"]'
  workflow_role: modelling
  skill_type: domain
---

# PyLops - Linear Operators Library

## Quick Reference

Run the Python blocks in order with PyLops 2.9.0. The synthetic examples
use unit sample spacing. For a real trace, match the wavelet's sampling
interval and time-zero index to the data before modelling.

```python
import numpy as np
import pylops
from pylops.optimization import basic, leastsquares, sparsity

n = 64
x = np.zeros(n)
x[[12, 30, 52]] = [1., -0.5, 0.25]
A = pylops.Diagonal(np.linspace(1., 2., n))
y = A @ x
x_adj = A.H @ y
x_est = A / y
assert np.allclose(x_est, x)
```

## Key Classes

| Class | Purpose |
|-------|---------|
| `LinearOperator` | Base class for all operators |
| `VStack/HStack` | Vertical/horizontal operator stacking |
| `BlockDiag` | Block diagonal operator composition |

## Essential Operations

### Basic Operators
```python
# Diagonal operator
D = pylops.Diagonal(np.array([1., 2., 3.]))
weighted = D @ np.ones(3)

# Derivatives
D1 = pylops.FirstDerivative(n, dtype='float64')
D2 = pylops.SecondDerivative(n, dtype='float64')
G = pylops.Gradient(dims=(64, 64), dtype='float64')
```

### Convolution
```python
wavelet = np.sin(np.linspace(0, 2*np.pi, 21)) * np.hanning(21)
C = pylops.signalprocessing.Convolve1D(n, h=wavelet, offset=10)
trace = C @ x
correlation = C.H @ trace
```

### Compose and Stack Operators
```python
B = pylops.Smoothing1D(5, n)
composed = B @ D1 @ A

# Stack operators
V = pylops.VStack([A, B])     # Vertical: (2n, n)
H = pylops.HStack([A, B])     # Horizontal: (n, 2n)
BD = pylops.BlockDiag([A, B]) # Block diagonal: (2n, 2n)
```

### Solve Inverse Problems
```python
# Normal equations
x_normal, info = leastsquares.normal_equations_inversion(A, y, [])

# Regularized inversion with smoothness
x_smooth, istop, itn, r1norm, r2norm = leastsquares.regularized_inversion(
    A, y, [D2], epsRs=[0.1], iter_lim=100, atol=1e-10, btol=1e-10
)
```

### Iterative Solvers
```python
from scipy.sparse.linalg import lsqr
x_lsqr = lsqr(A, y, iter_lim=100)[0]
x_cgls = basic.cgls(A, y, niter=100)[0]
```

### Sparsity-Promoting Inversion
```python
x_l1 = sparsity.fista(A, y, niter=100, eps=0.1)[0]
```

## Verify Adjoint (Dot Test)

```python
assert pylops.utils.dottest(C, verb=True)
```

## Common Patterns

### Seismic Deconvolution
```python
reflectivity = x.copy()
seismic = C @ reflectivity

# Deconvolve (regularized)
reflectivity_est, stop, iterations, *_ = leastsquares.regularized_inversion(
    C, seismic, [D2], epsRs=[0.01], iter_lim=300, atol=1e-10, btol=1e-10
)
residual = np.linalg.norm(C @ reflectivity_est - seismic)
```

### Image Denoising with TV
```python
clean = np.zeros((8, 8))
clean[:, 4:] = 1.
image = clean + np.random.default_rng(4).normal(0, 0.08, clean.shape)
ny, nx = image.shape
G = pylops.Gradient(dims=(ny, nx), kind="forward")
x_tv = sparsity.splitbregman(
    pylops.Identity(ny*nx), image.ravel(), [G],
    niter_inner=5, niter_outer=10, mu=1.0, epsRL1s=[0.1]
)[0].reshape(ny, nx)
```

## When to Use vs Alternatives

| Scenario | Recommendation |
|----------|---------------|
| Matrix-free linear operators for large inverse problems | **PyLops** - purpose-built, memory efficient |
| Sparse matrix operations with known structure | **scipy.sparse** - standard, well-documented |
| Simple convolution/deconvolution | **PyLops** - clean API with `Convolve1D` |
| Custom operators for small problems | **Custom NumPy/SciPy** - no extra dependency |
| GPU-accelerated linear algebra | Check CuPy support for each operator and solver |
| Seismic deconvolution or imaging operators | **PyLops** - rich signal processing operator library |

**Choose PyLops when**: You need matrix-free linear operators that scale to large problems
without forming explicit matrices. Its operator algebra (`@`, `VStack`, `BlockDiag`) and
built-in solvers (LSQR, FISTA, Split Bregman) make inverse problem workflows concise.

**Avoid PyLops when**: Your problem is small enough for explicit matrices (use NumPy/SciPy),
or you need nonlinear operators (PyLops is strictly linear).

## Common Workflows

### Regularized seismic deconvolution

- [ ] Define wavelet array and create `Convolve1D` operator
- [ ] Generate or load seismic trace data
- [ ] Run `pylops.utils.dottest(C)` to verify the adjoint
- [ ] Set up regularization operator (e.g., `SecondDerivative` for smoothness)
- [ ] Unpack `x, istop, itn, *_ = leastsquares.regularized_inversion(C, data, [Reg], epsRs=[eps])`
- [ ] Check the stopping reason and the data residual `np.linalg.norm(C @ x - data)`
- [ ] Compare estimated reflectivity against true (if available)
- [ ] Tune `epsRs` parameter: higher = smoother, lower = sharper
- [ ] For sparse solutions, use `pylops.optimization.sparsity.fista()` instead

## Tips

1. **Never form full matrix** - Use `.matvec()` and `.rmatvec()` for memory efficiency
2. **Check shapes** - Operators have `.shape` attribute like matrices
3. **Verify adjoint** - Always run `pylops.utils.dottest()` for custom operators
4. **Start simple** - Test on small problems before scaling up
5. **Report settings** - Record solver, tolerances, regularization and sample spacing

## References

- **[Operators Reference](references/operators.md)** - Complete list of available operators
- **[Solvers Reference](references/solvers.md)** - Solver methods and configuration options

## Scripts

- **[scripts/deconvolution.py](scripts/deconvolution.py)** - Seismic deconvolution example
