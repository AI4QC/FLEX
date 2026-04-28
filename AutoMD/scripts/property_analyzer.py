import math
import re
import subprocess
from pathlib import Path

from config import GMX_MODULE, logger


class PropertyAnalyzer:
    ENERGY_PROPS = ["Density", "Potential", "Enthalpy", "Temperature", "Volume"]
    EXTRA_UNITS = {
        "SelfDiffusion": "1e-5 cm^2/s",
        "RDF_FirstPeak_r": "nm",
        "RDF_FirstPeak_g": "1",
        "RDF_FirstMinimum_r": "nm",
        "RDF_CoordinationNumber": "1",
    }
    EXTRA_PROPS = [
        "SelfDiffusion",
        "RDF_FirstPeak_r",
        "RDF_FirstPeak_g",
        "RDF_FirstMinimum_r",
        "RDF_CoordinationNumber",
    ]

    @staticmethod
    def _run_shell(cmd: str, work_dir: Path, log_file: Path) -> bool:
        with open(log_file, "w", encoding="utf-8") as logf:
            res = subprocess.run(
                cmd,
                shell=True,
                executable="/bin/bash",
                cwd=work_dir,
                stdin=subprocess.DEVNULL,
                stdout=logf,
                stderr=subprocess.STDOUT,
            )
        return res.returncode == 0

    @classmethod
    def regenerate_energy_logs(cls, work_dir: Path, begin_ps: int = 2000):
        if not (work_dir / "md.edr").exists():
            return
        for prop in cls.ENERGY_PROPS:
            cmd = (
                f'{GMX_MODULE} && printf "{prop}\\n0\\n" | '
                f"gmx_mpi energy -f md.edr -b {begin_ps} -o {prop}.xvg > energy_{prop}.log 2>&1"
            )
            subprocess.run(
                cmd,
                shell=True,
                executable="/bin/bash",
                cwd=work_dir,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    @classmethod
    def compute_self_diffusion(cls, work_dir: Path, begin_ps: int = 2000, sample_dt_ps: int = 20):
        if not (work_dir / "md.xtc").exists() or not (work_dir / "md.tpr").exists():
            return None, None
        log_file = work_dir / "msd_analysis.log"
        cmd = (
            f'{GMX_MODULE} && printf "0\\n" | '
            f"gmx_mpi msd -f md.xtc -s md.tpr -b {begin_ps} -dt {sample_dt_ps} -o msd.xvg"
        )
        ok = cls._run_shell(cmd, work_dir, log_file)
        if not ok:
            return None, None

        xvg_text = (work_dir / "msd.xvg").read_text(encoding="utf-8", errors="ignore") if (work_dir / "msd.xvg").exists() else ""
        m = re.search(
            r'D\[[^\]]*\]\s*=\s*([+-]?\d*\.?\d+(?:[Ee][+-]?\d+)?)\s*\(\+/-\s*([+-]?\d*\.?\d+(?:[Ee][+-]?\d+)?)\)',
            xvg_text,
        )
        if not m:
            text = log_file.read_text(encoding="utf-8", errors="ignore")
            m = re.search(
                r"D\[[^\]]*\]\s*=\s*([+-]?\d*\.?\d+(?:[Ee][+-]?\d+)?)\s*\(\+/-\s*([+-]?\d*\.?\d+(?:[Ee][+-]?\d+)?)\)",
                text,
            )
        if not m:
            return None, None
        try:
            return float(m.group(1)), float(m.group(2))
        except ValueError:
            return None, None

    @staticmethod
    def _read_xvg_xy(xvg_file: Path):
        data = []
        if not xvg_file.exists():
            return data
        with open(xvg_file, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#") or s.startswith("@"):
                    continue
                parts = s.split()
                if len(parts) < 2:
                    continue
                try:
                    x = float(parts[0])
                    y = float(parts[1])
                    data.append((x, y))
                except ValueError:
                    continue
        return data

    @staticmethod
    def _estimate_number_density(work_dir: Path):
        top = work_dir / "system.top"
        gro = work_dir / "md.gro"
        if not top.exists() or not gro.exists():
            return None

        n_mols = 0
        in_mols = False
        with open(top, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith(";"):
                    continue
                if s.lower().startswith("[ molecules ]"):
                    in_mols = True
                    continue
                if in_mols and s.startswith("["):
                    break
                if in_mols:
                    parts = s.split()
                    if len(parts) >= 2:
                        try:
                            n_mols += int(parts[1])
                        except ValueError:
                            pass

        with open(gro, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
        if not lines:
            return None
        box = lines[-1].split()
        if len(box) < 3:
            return None
        try:
            vol = float(box[0]) * float(box[1]) * float(box[2])
        except ValueError:
            return None
        if vol <= 0 or n_mols <= 0:
            return None
        return n_mols / vol  # molecules / nm^3

    @staticmethod
    def _coordination_number(data, r_cut, rho):
        if not data or rho is None or r_cut is None:
            return None
        area = 0.0
        prev_r = None
        prev_g = None
        for r, g in data:
            if r > r_cut:
                break
            if prev_r is None:
                prev_r, prev_g = r, g
                continue
            dr = r - prev_r
            if dr <= 0:
                prev_r, prev_g = r, g
                continue
            f1 = prev_g * prev_r * prev_r
            f2 = g * r * r
            area += 0.5 * (f1 + f2) * dr
            prev_r, prev_g = r, g
        return 4.0 * math.pi * rho * area

    @staticmethod
    def _moving_average(values, window: int = 7):
        if not values:
            return values
        n = len(values)
        w = max(3, window)
        half = w // 2
        out = []
        for i in range(n):
            lo = max(0, i - half)
            hi = min(n, i + half + 1)
            out.append(sum(values[lo:hi]) / (hi - lo))
        return out

    @classmethod
    def compute_rdf_metrics(cls, work_dir: Path, begin_ps: int = 2000, sample_dt_ps: int = 20):
        if not (work_dir / "md.xtc").exists() or not (work_dir / "md.tpr").exists():
            return {}
        cmd = (
            f'{GMX_MODULE} && printf "0\\n0\\n" | '
            f"gmx_mpi rdf -f md.xtc -s md.tpr -b {begin_ps} -dt {sample_dt_ps} "
            f"-selrpos mol_com -seltype mol_com -o rdf.xvg"
        )
        ok = cls._run_shell(cmd, work_dir, work_dir / "rdf_analysis.log")
        if not ok:
            return {}

        data = cls._read_xvg_xy(work_dir / "rdf.xvg")
        if len(data) < 5:
            return {}

        # Build a cleaner working series for robust peak/minimum detection.
        filtered = [(r, g) for (r, g) in data if r >= 0.10 and not math.isnan(g)]
        if len(filtered) < 10:
            return {}
        rvals = [r for r, _ in filtered]
        gvals = [g for _, g in filtered]
        gs = cls._moving_average(gvals, window=7)

        max_g = max(gs)
        if max_g <= 0.05:
            return {}

        # Find first physically meaningful local maximum.
        peak_local = None
        peak_threshold = max(0.20 * max_g, 1.02 if max_g >= 1.0 else 0.20 * max_g)
        for i in range(1, len(gs) - 1):
            if rvals[i] < 0.15:
                continue
            if gs[i] >= gs[i - 1] and gs[i] >= gs[i + 1] and gs[i] >= peak_threshold:
                peak_local = i
                break
        if peak_local is None:
            peak_local = max(range(len(gs)), key=lambda i: gs[i])
        peak_r = rvals[peak_local]
        peak_g = gs[peak_local]

        # Find first local minimum after first peak.
        min_local = None
        for i in range(peak_local + 1, len(gs) - 1):
            if gs[i] <= gs[i - 1] and gs[i] <= gs[i + 1]:
                min_local = i
                break
        if min_local is None and peak_local + 1 < len(gs):
            hi = min(len(gs), peak_local + 1 + 300)
            min_local = min(range(peak_local + 1, hi), key=lambda i: gs[i])
        min_r = rvals[min_local] if min_local is not None and min_local > peak_local else None

        rho = cls._estimate_number_density(work_dir)
        coord = cls._coordination_number(filtered, min_r, rho)
        return {
            "RDF_FirstPeak_r": peak_r,
            "RDF_FirstPeak_g": peak_g,
            "RDF_FirstMinimum_r": min_r,
            "RDF_CoordinationNumber": coord,
        }

    @classmethod
    def analyze_work_dir(cls, work_dir: Path, begin_ps: int = 2000, sample_dt_ps: int = 20):
        cls.regenerate_energy_logs(work_dir, begin_ps=begin_ps)

        extras = {}
        d_mean, d_err = cls.compute_self_diffusion(work_dir, begin_ps=begin_ps, sample_dt_ps=sample_dt_ps)
        extras["SelfDiffusion"] = (d_mean, d_err, cls.EXTRA_UNITS["SelfDiffusion"])

        rdf_metrics = cls.compute_rdf_metrics(work_dir, begin_ps=begin_ps, sample_dt_ps=sample_dt_ps)
        for k in ["RDF_FirstPeak_r", "RDF_FirstPeak_g", "RDF_FirstMinimum_r", "RDF_CoordinationNumber"]:
            extras[k] = (rdf_metrics.get(k), None, cls.EXTRA_UNITS[k])
        return extras

    @staticmethod
    def _to_float_or_none(value):
        if value is None:
            return None
        text = str(value).strip()
        if not text or text.lower() in {"none", "nan"}:
            return None
        try:
            return float(text)
        except ValueError:
            return None

    @classmethod
    def load_summary_csv(cls, work_dir: Path):
        summary_file = work_dir / "Properties_Summary.csv"
        if not summary_file.exists():
            return {}

        parsed = {}
        with open(summary_file, "r", encoding="utf-8", errors="ignore") as f:
            header_seen = False
            for line in f:
                text = line.strip()
                if not text:
                    continue
                if not header_seen:
                    header_seen = True
                    continue
                parts = [p.strip() for p in text.split(",", 3)]
                if len(parts) < 4:
                    continue
                prop, mean_val, err_val, unit_val = parts
                parsed[prop] = (
                    cls._to_float_or_none(mean_val),
                    cls._to_float_or_none(err_val),
                    unit_val,
                )
        return parsed

    @classmethod
    def collect_existing_analysis(cls, work_dir: Path):
        extras = {prop: (None, None, cls.EXTRA_UNITS[prop]) for prop in cls.EXTRA_PROPS}

        summary_data = cls.load_summary_csv(work_dir)
        for prop in cls.EXTRA_PROPS:
            if prop in summary_data:
                extras[prop] = summary_data[prop]

        if extras["SelfDiffusion"][0] is None:
            d_mean, d_err = cls.compute_self_diffusion_from_existing(work_dir)
            extras["SelfDiffusion"] = (d_mean, d_err, cls.EXTRA_UNITS["SelfDiffusion"])

        rdf_missing = any(extras[prop][0] is None for prop in cls.EXTRA_PROPS if prop.startswith("RDF_"))
        if rdf_missing:
            rdf_metrics = cls.compute_rdf_metrics_from_existing(work_dir)
            for prop in cls.EXTRA_PROPS:
                if not prop.startswith("RDF_"):
                    continue
                if extras[prop][0] is None:
                    extras[prop] = (rdf_metrics.get(prop), None, cls.EXTRA_UNITS[prop])

        return extras

    @classmethod
    def compute_self_diffusion_from_existing(cls, work_dir: Path):
        xvg_file = work_dir / "msd.xvg"
        log_candidates = [work_dir / "msd_analysis.log", work_dir / "msd.log"]

        texts = []
        if xvg_file.exists():
            texts.append(xvg_file.read_text(encoding="utf-8", errors="ignore"))
        for log_file in log_candidates:
            if log_file.exists():
                texts.append(log_file.read_text(encoding="utf-8", errors="ignore"))

        pattern = re.compile(
            r'D\[[^\]]*\]\s*=\s*([+-]?\d*\.?\d+(?:[Ee][+-]?\d+)?)\s*\(\+/-\s*([+-]?\d*\.?\d+(?:[Ee][+-]?\d+)?)\)'
        )
        for text in texts:
            match = pattern.search(text)
            if not match:
                continue
            try:
                return float(match.group(1)), float(match.group(2))
            except ValueError:
                continue
        return None, None

    @classmethod
    def compute_rdf_metrics_from_existing(cls, work_dir: Path):
        data = cls._read_xvg_xy(work_dir / "rdf.xvg")
        if len(data) < 5:
            return {}

        filtered = [(r, g) for (r, g) in data if r >= 0.10 and not math.isnan(g)]
        if len(filtered) < 10:
            return {}
        rvals = [r for r, _ in filtered]
        gvals = [g for _, g in filtered]
        gs = cls._moving_average(gvals, window=7)

        max_g = max(gs)
        if max_g <= 0.05:
            return {}

        peak_local = None
        peak_threshold = max(0.20 * max_g, 1.02 if max_g >= 1.0 else 0.20 * max_g)
        for i in range(1, len(gs) - 1):
            if rvals[i] < 0.15:
                continue
            if gs[i] >= gs[i - 1] and gs[i] >= gs[i + 1] and gs[i] >= peak_threshold:
                peak_local = i
                break
        if peak_local is None:
            peak_local = max(range(len(gs)), key=lambda i: gs[i])
        peak_r = rvals[peak_local]
        peak_g = gs[peak_local]

        min_local = None
        for i in range(peak_local + 1, len(gs) - 1):
            if gs[i] <= gs[i - 1] and gs[i] <= gs[i + 1]:
                min_local = i
                break
        if min_local is None and peak_local + 1 < len(gs):
            hi = min(len(gs), peak_local + 1 + 300)
            min_local = min(range(peak_local + 1, hi), key=lambda i: gs[i])
        min_r = rvals[min_local] if min_local is not None and min_local > peak_local else None

        rho = cls._estimate_number_density(work_dir)
        coord = cls._coordination_number(filtered, min_r, rho)
        return {
            "RDF_FirstPeak_r": peak_r,
            "RDF_FirstPeak_g": peak_g,
            "RDF_FirstMinimum_r": min_r,
            "RDF_CoordinationNumber": coord,
        }
