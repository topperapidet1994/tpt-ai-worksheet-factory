import base64
import json
import re
import urllib.error
import urllib.parse
import urllib.request

SUPPORTED_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def sanitize_category(name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "_", (name or "").strip().lower()).strip("_")
    return clean or "general"


def _gh_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token.strip()}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "TPT-Worksheet-Factory",
    }


def _gh_request(method: str, url: str, token: str, payload: dict | None = None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=_gh_headers(token), method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"GitHub API Error ({e.code}): {body[:300]}") from e


def list_categories(repo: str, token: str, base_dir: str = "assets", branch: str = "main") -> list[str]:
    repo = (repo or "").strip()
    if not repo or not (token or "").strip():
        return []
    encoded = urllib.parse.quote(base_dir.strip("/"))
    q_branch = urllib.parse.quote((branch or "main").strip() or "main")
    url = f"https://api.github.com/repos/{repo}/contents/{encoded}?ref={q_branch}"
    try:
        items = _gh_request("GET", url, token)
        if not isinstance(items, list):
            return []
        return sorted([it["name"] for it in items if isinstance(it, dict) and it.get("type") == "dir"])
    except RuntimeError:
        return []


def list_images_in_category(
    repo: str,
    token: str,
    category: str,
    base_dir: str = "assets",
    branch: str = "main",
) -> list[dict]:
    repo = (repo or "").strip()
    if not repo or not (token or "").strip():
        return []
    cat = sanitize_category(category)
    path = f"{base_dir.strip('/')}/{cat}"
    encoded = urllib.parse.quote(path)
    q_branch = urllib.parse.quote((branch or "main").strip() or "main")
    url = f"https://api.github.com/repos/{repo}/contents/{encoded}?ref={q_branch}"
    try:
        items = _gh_request("GET", url, token)
        if not isinstance(items, list):
            return []
        out = []
        for it in items:
            if not isinstance(it, dict):
                continue
            name = str(it.get("name") or "")
            if it.get("type") == "file" and name.lower().endswith(SUPPORTED_EXTS):
                out.append({
                    "name": name,
                    "path": str(it.get("path") or f"{path}/{name}"),
                    "sha": str(it.get("sha") or ""),
                    "download_url": it.get("download_url", ""),
                    "category": cat,
                })
        out.sort(key=lambda x: x["name"].lower())
        return out
    except RuntimeError:
        return []


def fetch_image_bytes(
    download_url: str,
    repo: str = "",
    token: str = "",
    path: str = "",
    branch: str = "main",
) -> bytes:
    if download_url:
        try:
            req = urllib.request.Request(download_url, headers={"User-Agent": "TPT-Worksheet-Factory"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
                if data:
                    return data
        except Exception:
            if not (repo and token and path):
                raise

    if repo and token and path:
        encoded = urllib.parse.quote(path.lstrip("/"))
        q_branch = urllib.parse.quote((branch or "main").strip() or "main")
        url = f"https://api.github.com/repos/{repo.strip()}/contents/{encoded}?ref={q_branch}"
        data = _gh_request("GET", url, token)
        content_b64 = (data.get("content") or "").replace("\n", "")
        if content_b64:
            return base64.b64decode(content_b64)
    raise RuntimeError("ไม่สามารถดาวน์โหลดรูปจาก GitHub ได้")


def upload_images_bulk(
    repo: str,
    token: str,
    category: str,
    files: list[tuple[str, bytes]],
    base_dir: str = "assets",
    branch: str = "main",
) -> tuple[int, list[str]]:
    if not (repo or "").strip() or not (token or "").strip():
        raise ValueError("ต้องระบุ GitHub Repo (owner/repo) และ Token ก่อนครับ")
    cat = sanitize_category(category)
    ref_branch = (branch or "main").strip() or "main"
    uploaded = 0
    errors = []

    for filename, raw_bytes in files or []:
        if not raw_bytes:
            errors.append(f"{filename or 'unknown'}: ไฟล์ว่าง")
            continue
        safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", (filename or "asset.png").strip())
        if not safe_name.lower().endswith(SUPPORTED_EXTS):
            safe_name += ".png"
        path = f"{base_dir.strip('/')}/{cat}/{safe_name}"
        encoded = urllib.parse.quote(path)
        url = f"https://api.github.com/repos/{repo.strip()}/contents/{encoded}"

        sha = None
        try:
            existing = _gh_request("GET", f"{url}?ref={urllib.parse.quote(ref_branch)}", token)
            if isinstance(existing, dict):
                sha = existing.get("sha")
        except RuntimeError:
            sha = None

        payload = {
            "message": f"Upload worksheet asset: {path}",
            "content": base64.b64encode(raw_bytes).decode("ascii"),
            "branch": ref_branch,
        }
        if sha:
            payload["sha"] = sha

        try:
            _gh_request("PUT", url, token, payload=payload)
            uploaded += 1
        except Exception as e:
            errors.append(f"{safe_name}: {e}")

    return uploaded, errors


def delete_single_image(repo: str, token: str, path: str, sha: str, branch: str = "main"):
    encoded = urllib.parse.quote((path or "").strip("/"))
    ref_branch = (branch or "main").strip() or "main"
    url = f"https://api.github.com/repos/{(repo or '').strip()}/contents/{encoded}"
    payload = {
        "message": f"Delete worksheet asset: {path}",
        "sha": sha,
        "branch": ref_branch,
    }
    _gh_request("DELETE", url, token, payload=payload)


def delete_category_folder(
    repo: str,
    token: str,
    category: str,
    base_dir: str = "assets",
    branch: str = "main",
) -> tuple[int, list[str]]:
    items = list_images_in_category(repo, token, category, base_dir=base_dir, branch=branch)
    deleted = 0
    errors = []
    for it in items:
        try:
            delete_single_image(repo, token, it["path"], it["sha"], branch=branch)
            deleted += 1
        except Exception as e:
            errors.append(f"{it['name']}: {e}")
    return deleted, errors
