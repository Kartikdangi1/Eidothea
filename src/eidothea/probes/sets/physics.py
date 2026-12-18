"""Differentiable simulation of frequency-domain linear systems: optical interferometers and the same math elsewhere.

Topic probes for ``eidothea scan-arxiv-topics --set physics``, meant for a long window
(``--from 2011-01 --window 30``). Probe names carry their group:

* ``ifo_``   frequency-domain interferometer simulation (Finesse, Differometor), gravitational-wave
  detector design, quantum noise and sideband matrix formulations;
* ``slu_``   sparse direct solvers for fixed-sparsity complex systems swept over frequency: symbolic and
  numeric LU reuse (KLU, SuperLU, UMFPACK), Schur complements, low-rank updates;
* ``adj_``   implicit differentiation and adjoint methods for sparse linear systems, differentiable optics;
* ``jax_``   JAX / XLA compilation and autodiff efficiency;
* ``num_``, ``host_``, ``jvp_``, ``cold_``, ``iter_``  numerics and execution: iterative refinement,
  jaxpr interpreters and host callbacks, JVP transposition, compile and cold-start cost, Krylov recycling;
* ``xd_``    cross-domain analogues solving the same problem: circuits, power grids, FDFD and geophysics,
  structural dynamics, quantum transport, photonic cascades, model order reduction, sparse orderings.

The ``physics`` taxonomy tags the merged papers (``eidothea scan-to-sweep --taxonomy physics``).
"""

PROBES: dict[str, str] = {
    # --- A. Interferometer simulation & gravitational-wave detector design
    "ifo_finesse_differometor": '(abs:Finesse OR abs:Differometor OR abs:"PyKat" OR abs:"frequency-domain interferometer" OR abs:"interferometer simulator" OR abs:"interferometer simulation") AND (abs:gravitational OR abs:interferometer OR abs:optical OR abs:LIGO)',
    "ifo_gw_computational_design": '(abs:"gravitational-wave detector" OR abs:"gravitational wave detector" OR abs:"interferometer topology" OR abs:"optical configuration") AND (abs:"computational design" OR abs:"topology optimization" OR abs:"gradient-based" OR abs:differentiable OR abs:optimization) AND (abs:quantum OR abs:sensitivity OR abs:noise)',
    "ifo_quantum_noise_matrix": '(abs:"quantum noise" OR abs:"radiation pressure noise" OR abs:"shot noise" OR abs:"squeezed light" OR abs:"ponderomotive") AND (abs:"transfer matrix" OR abs:"scattering matrix" OR abs:"sideband" OR abs:"two-photon" OR abs:"homodyne" OR abs:"linear system") AND (abs:interferometer OR abs:gravitational OR abs:cavity)',
    "ifo_optomechanics_freq": '(abs:"optomechanical" OR abs:"radiation pressure") AND (abs:"frequency domain" OR abs:"susceptibility" OR abs:"audio-band" OR abs:"sideband") AND (abs:interferometer OR abs:cavity OR abs:LIGO)',
    # --- B. Sparse linear solvers, symbolic/numeric LU reuse & frequency sweeps
    "slu_klu_superlu_refactor": '(abs:KLU OR abs:SuperLU OR abs:UMFPACK OR abs:SuiteSparse OR abs:"sparse LU" OR abs:"sparse direct solver") AND (abs:"symbolic factorization" OR abs:"refactorization" OR abs:"sparsity pattern" OR abs:"circuit simulation" OR abs:"frequency")',
    "slu_freq_sweep_fast": '(abs:"frequency sweep" OR abs:"multi-frequency" OR abs:"fast frequency sweep" OR abs:"shifted linear system") AND (abs:"sparse" OR abs:"direct solver" OR abs:"LU factorization" OR abs:"Schur complement" OR abs:"reduced order" OR abs:"interpolation")',
    "slu_schur_condensation": '(abs:"Schur complement" OR abs:"static condensation" OR abs:"block elimination" OR abs:"Kron reduction" OR abs:"graph reduction") AND (abs:"sparse linear" OR abs:"sparse matrix" OR abs:"frequency domain" OR abs:"helmholtz" OR abs:"scattering" OR abs:"optical")',
    "slu_low_rank_woodbury": '(abs:"Sherman-Morrison" OR abs:"Woodbury" OR abs:"low-rank update" OR abs:"rank-one update") AND (abs:"sparse" OR abs:"linear solver" OR abs:"frequency" OR abs:"adjoint" OR abs:"sensitivity")',
    "slu_batched_sparse_solver": '(abs:"batched sparse" OR abs:"batch sparse" OR abs:"identical sparsity" OR abs:"same sparsity pattern") AND (abs:LU OR abs:solver OR abs:factorization OR abs:linear)',
    # --- C. Differentiable sparse solvers, implicit differentiation & adjoint optics
    "adj_implicit_sparse_solve": '(abs:"implicit differentiation" OR abs:"adjoint method" OR abs:"reverse-mode" OR abs:"custom VJP" OR abs:"differentiable programming") AND (abs:"sparse linear" OR abs:"linear solver" OR abs:"sparse matrix" OR abs:"direct solver" OR abs:"LU factorization")',
    "adj_differentiable_optics": '(abs:"differentiable" OR abs:"automatic differentiation" OR abs:"autodiff" OR abs:"adjoint") AND (abs:"optical simulation" OR abs:"photonic circuit" OR abs:"scattering matrix" OR abs:"transfer matrix" OR abs:"interferometer" OR abs:"S-matrix")',
    "adj_covariance_quadratic": '(abs:"adjoint" OR abs:"automatic differentiation" OR abs:"sensitivity analysis") AND (abs:"noise covariance" OR abs:"power spectral density" OR abs:"quadratic form" OR abs:"bilinear form" OR abs:"resolvent" OR abs:"Green function") AND (abs:frequency OR abs:linear OR abs:sparse)',
    # --- D. JAX / XLA compilation & autodiff efficiency
    "jax_physics_simulation": '(abs:JAX OR abs:XLA) AND (abs:"differentiable simulation" OR abs:"differentiable physics" OR abs:"optics" OR abs:"photonic" OR abs:"interferometer" OR abs:"sparse" OR abs:"PDE" OR abs:"scientific computing")',
    "jax_compile_autodiff_opt": '(abs:JAX OR abs:XLA OR abs:"StableHLO" OR abs:"MLIR") AND (abs:"compilation time" OR abs:"compile time" OR abs:"tracing" OR abs:"custom VJP" OR abs:"automatic differentiation" OR abs:"sparse Jacobian")',
    "jax_sparse_autodiff": '(abs:"sparse automatic differentiation" OR abs:"sparse Jacobian" OR abs:"sparse autodiff" OR abs:"implicit differentiation") AND (abs:JAX OR abs:Julia OR abs:Python OR abs:compiler OR abs:"scientific computing")',
    # --- E. Exact-system probes (interferometer solvers, sparse VJP)
    "ifo_urania_digital_discovery": '(abs:Urania OR abs:Differometor OR abs:"digital discovery" OR abs:"universal interferometer" OR abs:UIFO OR au:Krenn) AND (abs:gravitational OR abs:interferometer OR abs:LIGO OR abs:Finesse)',
    "slu_finesse_matrix_solver": '(abs:Finesse OR abs:"interferometer matrix" OR abs:"coupling matrix" OR abs:"homodyne" OR abs:"quantum noise") AND (abs:sparse OR abs:KLU OR abs:MISO OR abs:matrix OR abs:solver) AND (abs:gravitational OR abs:LIGO OR abs:interferometer)',
    "adj_linear_solve_vjp": '(abs:"linear solver" OR abs:"linear system" OR abs:"sparse solver" OR abs:"LU factorization") AND (abs:"automatic differentiation" OR abs:"reverse-mode" OR abs:"adjoint" OR abs:"VJP" OR abs:"implicit differentiation") AND (abs:JAX OR abs:PyTorch OR abs:Julia OR abs:SciPy OR abs:differentiable)',
    "slu_symbolic_numeric_lu": '(abs:"symbolic factorization" OR abs:"numeric factorization" OR abs:"numerical factorization" OR abs:"refactorization") AND (abs:"sparse LU" OR abs:"sparse direct" OR abs:SuperLU OR abs:KLU OR abs:UMFPACK OR abs:PARDISO)',
    # --- F. Numerics, host execution and compile cost
    "num_iterative_refinement": '(abs:"iterative refinement" OR abs:"mixed precision") AND (abs:"sparse" OR abs:"LU factorization" OR abs:"direct solver" OR abs:"linear system") AND (abs:accuracy OR abs:"ill-conditioned" OR abs:"backward error" OR abs:"high precision")',
    "num_illcond_sparse_accuracy": '(abs:"ill-conditioned" OR abs:"backward error" OR abs:"componentwise" OR abs:"pivot growth" OR abs:"static pivoting") AND (abs:"sparse LU" OR abs:"sparse direct" OR abs:"sparse linear" OR abs:SuperLU OR abs:MUMPS)',
    "host_jaxpr_interpreter": '(abs:jaxpr OR abs:"host callback" OR abs:pure_callback OR abs:"partial evaluation" OR abs:"program transformation") AND (abs:interpreter OR abs:staging OR abs:"just-in-time" OR abs:"tracing") AND (abs:JAX OR abs:"automatic differentiation" OR abs:"differentiable programming")',
    "jvp_transposition_reverse": '(abs:linearization OR abs:transposition OR abs:"forward-mode") AND (abs:"reverse-mode" OR abs:JVP OR abs:VJP OR abs:"vector-Jacobian") AND (abs:"automatic differentiation" OR abs:JAX OR abs:"differentiable programming")',
    "cold_start_compile_latency": '(abs:"cold start" OR abs:"startup time" OR abs:"time to first" OR abs:"compilation latency" OR abs:"ahead-of-time" OR abs:"compilation cache") AND (abs:JAX OR abs:Julia OR abs:Python OR abs:"scientific computing" OR abs:"compiler" OR abs:"numerical")',
    "iter_krylov_recycling": '(abs:"Krylov recycling" OR abs:"recycling Krylov" OR abs:"preconditioner reuse" OR abs:"sequence of linear systems" OR abs:"parametrized linear systems") AND (abs:sparse OR abs:frequency OR abs:GMRES OR abs:preconditioner)',
    # --- G. Cross-domain: the same math in other industries
    "xd_circuit_adjoint_noise": '(abs:"circuit simulation" OR abs:SPICE OR abs:"modified nodal analysis" OR abs:"harmonic balance" OR abs:"noise analysis") AND (abs:adjoint OR abs:"sensitivity analysis" OR abs:"sparse LU" OR abs:KLU OR abs:refactorization OR abs:"noise")',
    "xd_circuit_ac_sweep": '(abs:"AC analysis" OR abs:"small-signal" OR abs:"frequency response" OR abs:"harmonic balance") AND (abs:sparse OR abs:LU OR abs:Krylov OR abs:reuse OR abs:recycling OR abs:"model order reduction")',
    "xd_power_grid_sparse": '(abs:"power flow" OR abs:"contingency analysis" OR abs:"power system simulation" OR abs:"optimal power flow") AND (abs:sparse OR abs:"LU factorization" OR abs:refactorization OR abs:batched OR abs:"low-rank" OR abs:Woodbury OR abs:differentiable)',
    "xd_fdfd_helmholtz_multi": '(abs:FDFD OR abs:"frequency-domain" OR abs:Helmholtz OR abs:Maxwell OR abs:RCWA) AND (abs:"multiple frequencies" OR abs:adjoint OR abs:"sparse direct" OR abs:"factorization reuse" OR abs:"inverse design" OR abs:"multiple right-hand")',
    "xd_geophysics_fwi_direct": '(abs:"full-waveform inversion" OR abs:"seismic" OR abs:"CSEM" OR abs:"electromagnetic modeling") AND abs:"frequency domain" AND (abs:"sparse direct" OR abs:"multiple sources" OR abs:factorization OR abs:MUMPS OR abs:"LU")',
    "xd_structural_frf_substructuring": '(abs:"frequency response function" OR abs:substructuring OR abs:"component mode synthesis" OR abs:"dynamic condensation") AND (abs:sparse OR abs:Schur OR abs:reuse OR abs:sensitivity OR abs:adjoint OR abs:"model reduction")',
    "xd_negf_selected_inversion": '(abs:"selected inversion" OR abs:"recursive Green" OR abs:NEGF OR abs:"non-equilibrium Green" OR abs:"block-tridiagonal") AND (abs:sparse OR abs:algorithm OR abs:LU OR abs:efficient OR abs:"linear scaling")',
    "xd_photonic_cascade_smatrix": '(abs:"scattering matrix" OR abs:"S-matrix" OR abs:Redheffer OR abs:"coupled-mode" OR abs:"signal flow graph") AND (abs:"photonic circuit" OR abs:"integrated photonics" OR abs:"circuit simulation" OR abs:cascading OR abs:network) AND (abs:simulation OR abs:solver OR abs:differentiable OR abs:fast)',
    "xd_model_order_reduction_lti": '(abs:"model order reduction" OR abs:"balanced truncation" OR abs:"rational Krylov" OR abs:IRKA OR abs:"moment matching") AND (abs:"descriptor system" OR abs:"large-scale" OR abs:"frequency response" OR abs:parametric)',
    "xd_parametric_mor_sweep": '(abs:"parametric model order reduction" OR abs:"reduced basis" OR abs:"interpolation") AND (abs:"frequency sweep" OR abs:"frequency domain" OR abs:"sparse linear" OR abs:"wideband")',
    "xd_ordering_treewidth": '(abs:treewidth OR abs:"nested dissection" OR abs:"elimination ordering" OR abs:"minimum degree" OR abs:multifrontal OR abs:supernodal) AND (abs:sparse OR abs:LU OR abs:Cholesky OR abs:"direct solver")',
    "xd_neural_surrogate_optics": '(abs:"neural surrogate" OR abs:"deep learning surrogate" OR abs:"operator learning" OR abs:"neural operator") AND (abs:interferometer OR abs:photonic OR abs:optics OR abs:gravitational OR abs:"circuit")',
}

GROUPS: dict[str, tuple[str, ...]] = {
    'Interferometer simulation & gravitational-wave detector design': (
        'ifo_finesse_differometor',
        'ifo_gw_computational_design',
        'ifo_quantum_noise_matrix',
        'ifo_optomechanics_freq',
    ),
    'Sparse linear solvers, symbolic/numeric LU reuse & frequency sweeps': (
        'slu_klu_superlu_refactor',
        'slu_freq_sweep_fast',
        'slu_schur_condensation',
        'slu_low_rank_woodbury',
        'slu_batched_sparse_solver',
    ),
    'Differentiable sparse solvers, implicit differentiation & adjoint optics': (
        'adj_implicit_sparse_solve',
        'adj_differentiable_optics',
        'adj_covariance_quadratic',
    ),
    'JAX / XLA compilation & autodiff efficiency': (
        'jax_physics_simulation',
        'jax_compile_autodiff_opt',
        'jax_sparse_autodiff',
    ),
    'Exact-system probes (interferometer solvers, sparse VJP)': (
        'ifo_urania_digital_discovery',
        'slu_finesse_matrix_solver',
        'adj_linear_solve_vjp',
        'slu_symbolic_numeric_lu',
    ),
    'Numerics, host execution and compile cost': (
        'num_iterative_refinement',
        'num_illcond_sparse_accuracy',
        'host_jaxpr_interpreter',
        'jvp_transposition_reverse',
        'cold_start_compile_latency',
        'iter_krylov_recycling',
    ),
    'Cross-domain: the same math in other industries': (
        'xd_circuit_adjoint_noise',
        'xd_circuit_ac_sweep',
        'xd_power_grid_sparse',
        'xd_fdfd_helmholtz_multi',
        'xd_geophysics_fwi_direct',
        'xd_structural_frf_substructuring',
        'xd_negf_selected_inversion',
        'xd_photonic_cascade_smatrix',
        'xd_model_order_reduction_lti',
        'xd_parametric_mor_sweep',
        'xd_ordering_treewidth',
        'xd_neural_surrogate_optics',
    ),
}
