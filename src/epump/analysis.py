"""Paired-Hessian correlation and ePump L2 sensitivity."""
import math


def differences(values):
    """Return (member 2 - member 1)/2 for each paired direction."""
    values = [float(value) for value in values]
    if len(values) < 3 or len(values) % 2 != 1:
        raise ValueError('Expected central member followed by one or more eigenvector pairs')
    if not all(math.isfinite(value) for value in values):
        raise ValueError('Member values must be finite')
    return [(values[i + 1] - values[i]) / 2 for i in range(1, len(values), 2)]


def calculate(pdf_members, observable_members):
    """Return correlation cosine and signed L2 sensitivity; None means undefined."""
    pdf = differences(pdf_members)
    obs = differences(observable_members)
    if len(pdf) != len(obs):
        raise ValueError('PDF and observable must have the same eigenvector pairs')
    dot = sum(a * b for a, b in zip(pdf, obs))
    pdf_norm = math.sqrt(sum(a * a for a in pdf))
    obs_norm = math.sqrt(sum(b * b for b in obs))
    if pdf_norm <= 1e-20:
        return None, None
    sensitivity = dot / pdf_norm
    cosine = dot / (pdf_norm * obs_norm) if obs_norm > 0 else None
    return cosine, sensitivity
