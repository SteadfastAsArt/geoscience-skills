# PyLops Solvers Reference

## Table of Contents
- [Overview](#overview)
- [Least Squares](#least-squares)
- [Iterative Solvers](#iterative-solvers)
- [Sparsity-Promoting Solvers](#sparsity-promoting-solvers)
- [Regularized Inversion](#regularized-inversion)
- [Solver Selection Guide](#solver-selection-guide)
- [Advanced Options](#advanced-options)

## Overview

Run these blocks in order with PyLops 2.9.0. They share a small, noiseless
diagonal problem with three nonzero model samples and unit spacing.

```python
import numpy as np
import pylops
from pylops.optimization import basic, leastsquares, sparsity

n = 16
diagonal = np.linspace(1., 2., n)
A = pylops.Diagonal(diagonal)
truth = np.zeros(n)
truth[[3, 8, 12]] = [1., -0.5, 0.25]
y = A @ truth
Reg = pylops.SecondDerivative(n)
```

## Least Squares

### Normal Equations Inversion

The default SciPy engine uses iterative CG on the normal equations.
Use this for well-conditioned problems. Forming the normal equations
squares the condition number of a full-column-rank operator.

```python
# Solve (A^H A) x = A^H y
x_normal, info = leastsquares.normal_equations_inversion(A, y, [])

# With regularization
x_normal_reg, info_reg = leastsquares.normal_equations_inversion(
    A, y, [Reg], epsRs=[0.1], maxiter=100, rtol=1e-10
)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `Op` | LinearOperator | Forward operator |
| `y` | ndarray | Observed data |
| `Regs` | list | Regularization operators, empty for unregularized solves |
| `epsRs` | list | One scale per operator in `Regs` |
| `Weight` | LinearOperator | Data weighting |
| `NRegs` | list | Normal equations regularizers |
| `epsNRs` | list | Scales for `NRegs` |

SciPy CG returns `info == 0` on convergence.

### Regularized Inversion

The default SciPy engine uses LSQR on an augmented system. Each `epsRs`
entry scales a row block, giving its square as the penalty coefficient.

```python
# Minimize ||Ax - y||^2 + 0.1^2 ||Reg x||^2
x_reg, stop_reg, itn_reg, r1_reg, r2_reg = leastsquares.regularized_inversion(
    A, y, [Reg], epsRs=[0.1], iter_lim=100, atol=1e-10, btol=1e-10
)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `Op` | LinearOperator | Forward operator |
| `Regs` | list | Regularization operators |
| `y` | ndarray | Observed data |
| `epsRs` | list | Regularization weights |
| `x0` | ndarray | Initial guess |
| `**kwargs_solver` | dict | Passed to underlying solver |

## Iterative Solvers

These PyLops solvers live in `pylops.optimization.basic`. Use `niter`
here and `iter_lim` for SciPy LSQR.

### LSQR

Iterative least squares for large, sparse problems.

```python
(x_lsqr, istop, itn, r1norm, r2norm, anorm, acond,
 arnorm, xnorm, var, cost_lsqr) = basic.lsqr(A, y, damp=0.0, niter=100)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `Op` | LinearOperator | Forward operator |
| `y` | ndarray | Right-hand side |
| `damp` | float | Damping factor (Tikhonov) |
| `niter` | int | Maximum iterations |
| `atol`, `btol` | float | Convergence tolerances |
| `show` | bool | Print progress |

The eleventh item records the cost history.

### CGLS

Conjugate gradient for least squares.

```python
x_cgls, stop_cgls, itn_cgls, r1_cgls, r2_cgls, cost_cgls = basic.cgls(
    A, y, niter=100, tol=1e-10
)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `Op` | LinearOperator | Forward operator |
| `y` | ndarray | Right-hand side |
| `x0` | ndarray | Initial guess |
| `niter` | int | Maximum iterations |
| `tol` | float | Convergence tolerance |
| `show` | bool | Print progress |

### CG (Conjugate Gradient)

For symmetric positive definite systems.

```python
x_cg, itn_cg, cost_cg = basic.cg(A, y, niter=100, tol=1e-10)
```

## Sparsity-Promoting Solvers

Located in `pylops.optimization.sparsity`.

### ISTA (Iterative Shrinkage-Thresholding)

L1 minimization: `min ||Ax - y||^2 + eps * ||x||_1`

```python
alpha = 1 / np.max(diagonal**2)
x_ista, itn_ista, cost_ista = sparsity.ista(
    A, y, niter=100, eps=0.1, alpha=alpha, tol=1e-10
)
```

### FISTA (Fast ISTA)

Accelerated version of ISTA with momentum.

```python
x_fista, itn_fista, cost_fista = sparsity.fista(
    A, y, niter=100, eps=0.1, alpha=alpha, tol=1e-10
)
```

### ISTA/FISTA Parameters

| Parameter | Type | Description |
|-----------|------|-------------|
| `Op` | LinearOperator | Forward operator |
| `y` | ndarray | Observed data |
| `niter` | int | Maximum iterations |
| `eps` | float | L1 regularization weight |
| `tol` | float | Convergence tolerance |
| `alpha` | float | Step size (auto-computed if None) |
| `eigsdict` | dict | Options for eigenvalue estimation |
| `threshkind` | str | 'soft' or 'hard' thresholding |
| `show` | bool | Print progress |

### OMP (Orthogonal Matching Pursuit)

Greedy sparse recovery.

```python
x_omp, itn_omp, cost_omp = sparsity.omp(
    A, y,
    niter_outer=10,  # Max non-zero coefficients
    niter_inner=100,
    sigma=1e-4,      # Noise level
    show=False
)
```

### Split Bregman

For total variation regularization.

```python
G = pylops.FirstDerivative(n, kind="forward")
x_tv, itn_tv, cost_tv = sparsity.splitbregman(
    A, y, [G],
    niter_inner=5,
    niter_outer=10,
    mu=1.0,                  # Data fidelity weight
    epsRL1s=[0.1],           # L1 regularization weights
    tol=1e-6,
    show=False
)
```

| Parameter | Type | Description |
|-----------|------|-------------|
| `Op` | LinearOperator | Forward operator (e.g., Identity for denoising) |
| `RegsL1` | list | Operators for L1 penalty (e.g., Gradient for TV) |
| `y` | ndarray | Observed data |
| `niter_inner` | int | Inner iterations |
| `niter_outer` | int | Outer (Bregman) iterations |
| `mu` | float | Data fidelity weight |
| `epsRL1s` | list | L1 regularization weights |

## Regularized Inversion

### Right-preconditioned least squares

The solver fits `A @ P @ z` to the data and returns the model `P @ z`.
For this diagonal example the preconditioner is exact.

```python
P = pylops.Diagonal(1. / diagonal)
x_pre, stop_pre, itn_pre, *_ = leastsquares.preconditioned_inversion(
    A, y, P, iter_lim=100
)
```

### Gaussian maximum a posteriori estimate

Assume independent Gaussian data errors and an independent zero-mean
Gaussian model prior with constant standard deviations. The ratio below
scales the identity penalty. This returns a point estimate only.

```python
sigma_data, sigma_prior = 0.1, 0.5
x_map, *_ = leastsquares.regularized_inversion(
    A, y, [pylops.Identity(n)], epsRs=[sigma_data / sigma_prior]
)
```

## Solver Selection Guide

| Problem Type | Recommended Solver | When to Use |
|--------------|-------------------|-------------|
| Normal equations | `normal_equations_inversion` | Well-conditioned problem |
| Rectangular least squares | `lsqr` or `cgls` | Forward and adjoint available |
| Hermitian positive definite | `cg` | Solve the square system directly |
| Sparse solution | `ista`/`fista` | Want L1 regularization |
| Very sparse | `omp` | Known sparsity level |
| TV denoising | `splitbregman` | Preserve edges in images |
| Ill-conditioned | `regularized_inversion` | Need explicit regularization |

### Problem Size Guidelines

Estimate memory use and time a forward and adjoint application before
choosing an iteration budget. Check convergence on representative data.

## Advanced Options

### Monitoring Convergence

```python
# With callback
costs = []
def callback(x):
    costs.append(np.linalg.norm(A @ x - y))

x_monitored = basic.lsqr(A, y, niter=100, callback=callback)[0]
```

### Warm Starting

```python
# Use previous solution as initial guess
x0 = 0.9 * x_lsqr
x_warm = basic.cgls(A, y, x0=x0, niter=50, tol=1e-10)[0]
```

### Custom Stopping Criteria

```python
# Stop when residual norm is small enough
x_tight, stop_tight, itn_tight, *_ = basic.lsqr(A, y, niter=1000, atol=1e-10, btol=1e-10)
print(f"Stopped after {itn_tight} iterations with code {stop_tight}")
```

### LSQR Stop Conditions

Codes 1 and 2 indicate an approximate solution and a least-squares
solution, respectively. Check the iteration count against the limit
and recompute the data residual independently of the solver history.

### Regularization Parameter Selection

```python
# L-curve method (manual)
eps_values = np.logspace(-4, 1, 20)
residuals = []
reg_norms = []

for eps in eps_values:
    x, *_ = leastsquares.regularized_inversion(
        A, y, [Reg], epsRs=[eps], iter_lim=100, atol=1e-10, btol=1e-10
    )
    residuals.append(np.linalg.norm(A @ x - y))
    reg_norms.append(np.linalg.norm(Reg @ x))

# Plot L-curve
import matplotlib.pyplot as plt
plt.loglog(residuals, reg_norms, 'o-')
plt.xlabel('Residual norm')
plt.ylabel('Regularization norm')
```

### GPU Acceleration

Check CuPy compatibility for the operator and solver, then compare a
small device run against a CPU reference. The examples above use NumPy.
