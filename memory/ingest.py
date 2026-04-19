"""L0 raw/ text extraction and domain classification.

Pure logic module — no side effects, no LLM calls.
"""

from __future__ import annotations

import json as _json
from pathlib import Path

# ---------------------------------------------------------------------------
# Domain keyword map
#
# Each key is a domain name corresponding to wiki/domains/<key>.md.
# The value is the list of keywords used for case-insensitive matching.
# "general" is the explicit fallback domain — it has no keywords and is
# never matched by the loop; identify_domain() returns ["general"] when
# no other domain matches.
# ---------------------------------------------------------------------------
DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "embedded": [
        "RTOS", "FreeRTOS", "firmware", "ARM", "Cortex", "microcontroller",
        "bare-metal", "HAL", "JTAG", "CAN bus", "SPI", "I2C", "UART",
        "linker script", "bootloader", "embedded C",
    ],
    "iot": [
        "MQTT", "ESP32", "IoT", "sensor", "edge computing",
        "Raspberry Pi", "Arduino", "Zigbee", "LoRa", "LoRaWAN",
        "device fleet", "OTA update", "telemetry",
    ],
    "backend": [
        "REST", "GraphQL", "microservices", "API", "Node.js",
        "Python", "Go", "Java", "Spring Boot", "FastAPI", "Django",
        "PostgreSQL", "MySQL", "Redis", "message queue", "gRPC",
    ],
    "frontend": [
        "React", "Vue", "Angular", "TypeScript", "JavaScript",
        "CSS", "HTML", "webpack", "Vite", "Next.js", "Nuxt",
        "UI component", "design system", "accessibility",
    ],
    "ml": [
        "machine learning", "deep learning", "neural network",
        "PyTorch", "TensorFlow", "scikit-learn", "NLP", "LLM",
        "fine-tuning", "inference", "model training", "RAG",
        "embedding", "transformer", "RLHF",
    ],
    "data": [
        "ETL", "data pipeline", "Spark", "Kafka", "dbt", "Airflow",
        "data warehouse", "BigQuery", "Snowflake", "Redshift",
        "Pandas", "NumPy", "data lake", "stream processing",
    ],
    "devops": [
        "CI/CD", "Docker", "Kubernetes", "Terraform", "Ansible",
        "Jenkins", "GitOps", "Helm", "Prometheus", "Grafana",
        "SRE", "observability", "infrastructure as code",
    ],
    "security": [
        "penetration testing", "vulnerability", "OWASP", "CVE",
        "authentication", "cryptography", "SOC 2", "GDPR",
        "zero trust", "threat model", "security audit", "SIEM",
    ],
    "mobile": [
        "iOS", "Android", "Swift", "Kotlin", "React Native",
        "Flutter", "Xcode", "App Store", "Play Store", "SwiftUI",
    ],
    "cloud": [
        "AWS", "GCP", "Azure", "S3", "Lambda", "EC2",
        "CloudFormation", "IAM", "VPC", "serverless", "CDN",
        "managed service", "multi-cloud",
    ],
    # Explicit fallback — no keywords, never matched by the loop.
    # identify_domain() returns ["general"] when nothing else matches.
    "general": [],
}


def extract_text(path: Path) -> str:
    """Extract text from *path*, dispatching by file extension.

    Supports: .pdf, .docx, .json, .md, .txt
    Raises ValueError for unsupported extensions.
    """
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _extract_pdf(path)
    if ext == ".docx":
        return _extract_docx(path)
    if ext == ".json":
        return _extract_json(path)
    if ext in (".md", ".txt"):
        return path.read_text(encoding="utf-8")
    raise ValueError(f"Unsupported file extension: {ext!r}")


def identify_domain(text: str) -> list[str]:
    """Return domain names whose keywords appear in *text* (case-insensitive).

    Always returns at least ["general"] — never an empty list.
    Multi-domain files return all matching domain names.
    """
    text_lower = text.lower()
    matched = [
        domain
        for domain, keywords in DOMAIN_KEYWORDS.items()
        if keywords and any(kw.lower() in text_lower for kw in keywords)
    ]
    return matched if matched else ["general"]


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------


def _extract_pdf(path: Path) -> str:
    import pdfplumber  # noqa: PLC0415

    with pdfplumber.open(path) as pdf:
        pages = [page.extract_text() or "" for page in pdf.pages]
    return "\n".join(pages)


def _extract_docx(path: Path) -> str:
    import docx  # noqa: PLC0415

    doc = docx.Document(str(path))
    return "\n".join(para.text for para in doc.paragraphs)


def _extract_json(path: Path) -> str:
    data = _json.loads(path.read_text(encoding="utf-8"))
    return _flatten_json(data)


def _flatten_json(obj: object, depth: int = 0) -> str:
    """Recursively flatten nested JSON into readable key: value lines."""
    if depth > 8:
        return str(obj)
    if isinstance(obj, dict):
        lines = []
        for k, v in obj.items():
            child = _flatten_json(v, depth + 1)
            if "\n" in child:
                lines.append(f"{k}:\n{child}")
            else:
                lines.append(f"{k}: {child}")
        return "\n".join(lines)
    if isinstance(obj, list):
        return "\n".join(_flatten_json(item, depth + 1) for item in obj)
    return str(obj)
