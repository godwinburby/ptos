import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BASELINE = Path(__file__).with_name("template_class_baseline.json")
CLASS_ATTR_RE = re.compile(r"\bclass\s*=\s*['\"]([^'\"]*)['\"]")
CSS_CLASS_RE = re.compile(r"(?<![\w-])\.([A-Za-z_][\w-]*)")
CLASS_TOKEN_RE = re.compile(r"^[A-Za-z_][\w-]*$")

# These are prefixes whose suffix is assembled from the record kind at runtime.
DYNAMIC_PREFIXES = ("folder-kind-",)

# Intentional hook-only classes belong here with a reason if the scan finds one.
HOOK_ONLY_CLASSES = {
    # Styled in web_templates/routines.html local <style> (template-local, not in web_static/css).
    "rv-block-main": "routines day-view block main row (template-local style)",
    "rv-block-meta": "routines day-view block metadata row (template-local style)",
    "rv-block-marker": "routines day-view timeline marker (template-local style)",
    "rv-block-del": "routines day-view delete hook (template-local style)",
    "overdue": "routine due-state marker styled by template-local/context selectors",
    "rc-main": "routines cards main row (template-local style)",
    "rc-meta": "routines cards metadata row (template-local style)",
    "rc-desc": "routines cards title hook (template-local style)",
    "rc-del": "routines cards delete hook (template-local style)",
    "cal-configure": "calendar controls configure link (template-local style)",
    "cal-controls": "calendar controls disclosure (template-local style)",
    "cal-controls-body": "calendar controls content row (template-local style)",
}

REQUIRED_THRESHOLD_CLASSES = {
    "thr-row", "thr-compact", "thr-name", "thr-bar-wrap", "thr-bar-bg",
    "thr-bar-fill", "thr-vals", "thr-status", "add-threshold-match-area",
    "add-threshold-match-heading",
}


def _class_tokens(text):
    return {token for match in CLASS_ATTR_RE.finditer(text)
            for token in match.group(1).split()
            if CLASS_TOKEN_RE.fullmatch(token)}


def _css_classes():
    classes = set()
    for path in (ROOT / "web_static" / "css").glob("*.css"):
        css = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
        classes.update(CSS_CLASS_RE.findall(css))
    return classes


def _used_classes():
    used = set()
    for path in (ROOT / "web_templates").glob("*.html"):
        used.update(_class_tokens(path.read_text(encoding="utf-8")))
    for path in (ROOT / "web_static" / "js").glob("*.js"):
        used.update(_class_tokens(path.read_text(encoding="utf-8")))
    return used


def _missing_classes():
    used = _used_classes()
    css = _css_classes()
    return {token for token in used - css - set(HOOK_ONLY_CLASSES)
            if not any(token.endswith("-") and token.startswith(prefix)
                       for prefix in DYNAMIC_PREFIXES)}


def test_template_and_script_class_ratchet():
    baseline_data = json.loads(BASELINE.read_text(encoding="utf-8"))
    baseline = set(baseline_data["classes"])
    missing = _missing_classes()
    introduced = sorted(missing - baseline)
    count_increased = len(missing) > baseline_data["count"]
    assert not introduced and not count_increased, (
        f"Missing class tokens increased from {baseline_data['count']} to {len(missing)}. "
        "New offenders:\n" + "\n".join(introduced))


def test_add_threshold_preview_classes_have_css_rules():
    css = _css_classes()
    missing = sorted(REQUIRED_THRESHOLD_CLASSES - css)
    assert not missing, "Threshold preview classes missing CSS selectors:\n" + "\n".join(missing)
