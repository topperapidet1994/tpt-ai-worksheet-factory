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


def list_categories(repo: str, token: str, base_dir: str = "assets") -> list[str]:
    repo = repo.strip()
    if not repo or not token:
        return []
    encoded = urllib.parse.quote(base_dir.strip("/"))
    url = f"https://api.github.com/repos/{repo}/contents/{encoded}"
    try:
        items = _gh_request("GET", url, token)
        if not isinstance(items, list):
            return []
        return sorted([it["name"] for it in items if it.get("type") == "dir"])
    except RuntimeError:
        return []


def list_images_in_category(repo: str, token: str, category: str, base_dir: str = "assets") -> list[dict]:
    repo = repo.strip()
    if not repo or not token:
        return []
    cat = sanitize_category(category)
    path = f"{base_dir.strip('/')}/{cat}"
    encoded = urllib.parse.quote(path)
    url = f"https://api.github.com/repos/{repo}/contents/{encoded}"
    try:
        items = _gh_request("GET", url, token)
        if not isinstance(items, list):
            return []
        out = []
        for it in items:
            if it.get("type") == "file" and it.get("name", "").lower().endswith(SUPPORTED_EXTS):
                out.append({
                    "name": it["name"],
                    "path": it["path"],
                    "sha": it["sha"],
                    "download_url": it.get("download_url", ""),
                    "category": cat,
                })
        return out
    except RuntimeError:
        return []


def fetch_image_bytes(download_url: str, repo: str = "", token: str = "", path: str = "") -> bytes:
    if download_url:
        req = urllib.request.Request(download_url, headers={"User-Agent": "TPT-Worksheet-Factory"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read()
    if repo and token and path:
        encoded = urllib.parse.quote(path)
        url = f"https://api.github.com/repos/{repo}/contents/{encoded}"
        data = _gh_request("GET", url, token)
        content_b64 = (data.get("content") or "").replace("\n", "")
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
    if not repo.strip() or not token.strip():
        raise ValueError("ต้องระบุ GitHub Repo (owner/repo) และ Token ก่อนครับ")
    cat = sanitize_category(category)
    uploaded = 0
    errors = []

    for filename, raw_bytes in files:
        safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", filename.strip())
        if not safe_name.lower().endswith(SUPPORTED_EXTS):
            safe_name += ".png"
        path = f"{base_dir.strip('/')}/{cat}/{safe_name}"
        encoded = urllib.parse.quote(path)
        url = f"https://api.github.com/repos/{repo.strip()}/contents/{encoded}"

        sha = None
        try:
            existing = _gh_request("GET", f"{url}?ref={urllib.parse.quote(branch)}", token)
            if isinstance(existing, dict):
                sha = existing.get("sha")
        except RuntimeError:
            sha = None

        payload = {
            "message": f"Upload worksheet asset: {path}",
            "content": base64.b64encode(raw_bytes).decode("ascii"),
            "branch": branch,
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
    encoded = urllib.parse.quote(path.strip("/"))
    url = f"https://api.github.com/repos/{repo.strip()}/contents/{encoded}"
    payload = {
        "message": f"Delete worksheet asset: {path}",
        "sha": sha,
        "branch": branch,
    }
    _gh_request("DELETE", url, token, payload=payload)


def delete_category_folder(
    repo: str,
    token: str,
    category: str,
    base_dir: str = "assets",
    branch: str = "main",
) -> tuple[int, list[str]]:
    items = list_images_in_category(repo, token, category, base_dir=base_dir)
    deleted = 0
    errors = []
    for it in items:
        try:
            delete_single_image(repo, token, it["path"], it["sha"], branch=branch)
            deleted += 1
        except Exception as e:
            errors.append(f"{it['name']}: {e}")
    return deleted, errors
