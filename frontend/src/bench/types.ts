// The Benchmarks tab's data (GET /api/bench, backend t2s/bench/tab.py).

export interface BenchAlgorithm {
  id: string;
  selector: string;
  label: string;
  about: string;
}

export interface BenchRunRow {
  algorithm: string;
  seed: number;
  /** used length of the best layout (mm); null when the run ended without a valid layout */
  L: number | null;
  /** centre-of-mass error of the best layout (mm) */
  D: number | null;
  /** largest principal moment of inertia about the centre of mass (kg·m²) */
  I_max?: number | null;
  /** trace of the inertia tensor (kg·m²) */
  I_trace?: number | null;
  /** products of inertia, normalised (kg·m²): how far the principal axes tilt from the CubeSat's axes */
  I_products?: number | null;
  /** thermal proxy (geometry only): mean distance from each part's centre to the nearest side panel (mm) */
  heat_mean_mm?: number | null;
  /** the same for the worst-placed part (mm) */
  heat_max_mm?: number | null;
  feasible: boolean;
  /** re-validated on the true meshes */
  valid: boolean | null;
  seconds: number;
  effort: number;
  first_valid_effort: number | null;
  first_valid_s: number | null;
  /** [effort, L of the best layout, its score] every 100 units; nulls while the best layout is not valid */
  trace: [number, number | null, number | null][];
}

export interface BenchConfig {
  source: 'project' | 'dataset';
  mode: 'quick' | 'thorough';
  instance?: string;
  label: string;
  parts: number;
  stage: number;
  preset: string;
  budget: number;
  seeds: number;
  known_optimum_mm: number | null;
  algorithms: BenchAlgorithm[];
  started: string;
  form_factor?: string;
  workers?: number;
  /** the parts' total mass, the same for every algorithm (kg) */
  mass_kg?: number;
  mass_missing?: number;
}

export interface BenchTest {
  a: string;
  b: string;
  n: number;
  p_holm: number;
  a12: number;
  verdict: string;
}

export interface BenchResult {
  id: string;
  status: 'RUNNING' | 'DONE' | 'STOPPED' | 'FAILED';
  progress: number | null;
  error: string | null;
  config: BenchConfig;
  runs: BenchRunRow[];
  jobs: number;
  errors: { algorithm: string; seed: number; error: string }[];
  tests: BenchTest[];
  history: string[];
}

export interface BenchOptions {
  project: { name: string; parts: number; stage: number; form_factor: string; algorithms: BenchAlgorithm[] };
  dataset: { id: string; label: string; stage: number }[];
  modes: Record<'quick' | 'thorough', { budget: number; seeds: number }>;
}
