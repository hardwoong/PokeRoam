"""Cross-platform GitHub Secret Gist sync for Friends & Guest Visiting (macOS <-> Windows)."""
from __future__ import annotations

import json
import os
import random
import re
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

from .catalog import PokemonCatalog
from .l10n import L

WORKER_BASE_URL = "https://pokeroam-sync.swpark0430.workers.dev"
PROFILE_FILE_NAME = "pokeroam_profile.json"
CLOUD_SAVE_FILE_NAME = "pokeroam_save.json"
REMOTE_VERSION_URL = "https://raw.githubusercontent.com/hardwoong/PokeRoam/main/Sources/PokeRoam/Resources/version.json"
_HEX_RE = re.compile(r"^[0-9a-fA-F]{20,40}$")
_CODE_RE = re.compile(r"^[A-Z0-9]{6}$")


def generate_friend_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(random.choice(alphabet) for _ in range(6))


def generate_device_secret() -> str:
    return uuid.uuid4().hex


@dataclass(frozen=True)
class AppVersionInfo:
    version: str
    notes: str = ""


def load_local_version() -> AppVersionInfo:
    import sys

    here = Path(__file__).resolve().parent
    candidates: List[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "version.json")
    candidates.extend(
        [
            here.parent / "version.json",
            here.parent.parent / "Sources" / "PokeRoam" / "Resources" / "version.json",
        ]
    )
    for p in candidates:
        if p.is_file():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                return AppVersionInfo(version=str(d.get("version", "1.5.0")), notes=str(d.get("notes", "")))
            except Exception:
                pass
    return AppVersionInfo(version="1.5.0", notes="")


def is_remote_newer(remote: str, local: str) -> bool:
    try:
        r_parts = [int(x) for x in remote.split(".") if x.isdigit()]
        l_parts = [int(x) for x in local.split(".") if x.isdigit()]
    except Exception:
        return False
    n = max(len(r_parts), len(l_parts))
    for i in range(n):
        rv = r_parts[i] if i < len(r_parts) else 0
        lv = l_parts[i] if i < len(l_parts) else 0
        if rv != lv:
            return rv > lv
    return False


def fetch_remote_version() -> Optional[AppVersionInfo]:
    req = urllib.request.Request(REMOTE_VERSION_URL, headers={"User-Agent": "PokeRoam-Win/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status != 200:
                return None
            d = json.loads(resp.read().decode("utf-8"))
            return AppVersionInfo(version=str(d.get("version", "")), notes=str(d.get("notes", "")))
    except Exception:
        return None


@dataclass
class FriendRoamingPet:
    species_id: int
    level: int = 1
    gender: str = "genderless"
    is_shiny: bool = False
    active_form_id: Optional[str] = None

    def to_dict(self) -> dict:
        d = {
            "speciesId": self.species_id,
            "level": self.level,
            "gender": self.gender,
            "isShiny": self.is_shiny,
        }
        if self.active_form_id is not None:
            d["activeFormId"] = self.active_form_id
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "FriendRoamingPet":
        return cls(
            species_id=int(d["speciesId"]),
            level=int(d.get("level", 1)),
            gender=str(d.get("gender", "genderless")),
            is_shiny=bool(d.get("isShiny", False)),
            active_form_id=d.get("activeFormId"),
        )


MAX_ROAMING = 12  # The server keeps no more than this in `roaming`. The rest of a larger party goes into `box`.
MAX_BOX_LENGTH = 4000
_GENDER_CODE = {"male": "m", "female": "f", "genderless": "n"}
_BOX_RE = re.compile(r"([0-9]{1,5})([mfn])(s?)([0-9]{1,3})(?:~(.+))?")


def encode_box(pets: List[FriendRoamingPet]) -> str:
    """Many Pokémon in little text, as the server takes 6 KB per profile: species, gender (m, f, n), "s" if shiny,
    level, and "~" with the form, like "25m12,6fs50~mega_0001". FriendSyncService.swift reads and writes the same."""
    text = ""
    for p in pets:
        form = f"~{p.active_form_id}" if p.active_form_id else ""
        entry = f"{',' if text else ''}{p.species_id}{_GENDER_CODE.get(p.gender, 'n')}{'s' if p.is_shiny else ''}{p.level}{form}"
        if len(text) + len(entry) > MAX_BOX_LENGTH:
            break
        text += entry
    return text


def decode_box(text: str) -> List[FriendRoamingPet]:
    """Skips what it cannot read. The text comes from other people's computers."""
    genders = {code: gender for gender, code in _GENDER_CODE.items()}
    pets = []
    for entry in text[:MAX_BOX_LENGTH].split(","):
        m = _BOX_RE.fullmatch(entry)
        if m and 1 <= int(m[4]) <= 100 and PokemonCatalog.shared().species(int(m[1])):
            pets.append(FriendRoamingPet(int(m[1]), int(m[4]), genders[m[2]], bool(m[3]), m[5]))
    return pets


def hidden_note(count: int, is_shared: bool) -> str:
    if is_shared:
        return L(f"목록이 길어서 {count}마리는 빠졌어요.", f"The list is too long, so {count} are left out.")
    return L(f"나머지 {count}마리는 친구가 새 버전에서 '모두 보여주기'를 켜면 보여요.",
             f'You can see the other {count} once your friend turns on "Show All" in the new version.')


@dataclass
class FriendProfile:
    nickname: str
    platform: str
    updated_at: float
    discovered_count: int
    shiny_count: int
    total_owned: int
    roaming: List[FriendRoamingPet] = field(default_factory=list)
    today_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    version: int = 1
    # Everything owned besides `roaming`, written by encode_box. Missing if the friend does not show it.
    box: Optional[str] = None
    can_trade: Optional[bool] = None  # The friend's app is new enough to answer a trade offer

    @property
    def box_pets(self) -> List[FriendRoamingPet]:
        return decode_box(self.box or "")

    @property
    def hidden_count(self) -> int:
        return max(0, self.total_owned - len(self.roaming) - len(self.box_pets))

    def to_dict(self) -> dict:
        d = {
            "version": self.version,
            "nickname": self.nickname,
            "platform": self.platform,
            "updatedAt": self.updated_at,
            "discoveredCount": self.discovered_count,
            "shinyCount": self.shiny_count,
            "totalOwned": self.total_owned,
            "roaming": [p.to_dict() for p in self.roaming],
        }
        if self.today_tokens is not None:
            d["todayTokens"] = self.today_tokens
        if self.total_tokens is not None:
            d["totalTokens"] = self.total_tokens
        if self.box is not None:
            d["box"] = self.box
        if self.can_trade is not None:
            d["canTrade"] = self.can_trade
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "FriendProfile":
        return cls(
            version=int(d.get("version", 1)),
            nickname=str(d.get("nickname", "트레이너")),
            platform=str(d.get("platform", "windows")),
            updated_at=float(d.get("updatedAt", 0.0)),
            discovered_count=int(d.get("discoveredCount", 0)),
            shiny_count=int(d.get("shinyCount", 0)),
            total_owned=int(d.get("totalOwned", 0)),
            roaming=[FriendRoamingPet.from_dict(x) for x in d.get("roaming", [])],
            today_tokens=int(d["todayTokens"]) if d.get("todayTokens") is not None else None,
            total_tokens=int(d["totalTokens"]) if d.get("totalTokens") is not None else None,
            box=d["box"] if isinstance(d.get("box"), str) else None,
            can_trade=d["canTrade"] if isinstance(d.get("canTrade"), bool) else None,
        )


@dataclass
class FriendShareConfig:
    nickname: str = "트레이너"
    friend_code: str = field(default_factory=generate_friend_code)
    device_secret: str = field(default_factory=generate_device_secret)
    gist_id: Optional[str] = None
    share_url: Optional[str] = None
    # Off until the user presses the start button on the Friends tab
    sharing_enabled: bool = False
    share_tokens: bool = False
    # Whether friends see everything I own. None until it was asked: sharing from 2.1.0 or older covered the roaming party only.
    share_box: Optional[bool] = None
    # Set while the server may hold my profile, and removed once it has been cleared
    last_published_at: Optional[float] = None
    cloud_save_gist_id: Optional[str] = None
    last_cloud_sync_at: Optional[float] = None
    # (code, secret) of profiles that may still be on the server under earlier codes. Each stays until emptied.
    abandoned_profiles: list[tuple[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = {
            "nickname": self.nickname,
            "friendCode": self.friend_code,
            "deviceSecret": self.device_secret,
            "sharingEnabled": self.sharing_enabled,
            # What versions before 2.0 read, where it was on without asking. Kept equal so they stay quiet too.
            "autoPublish": self.sharing_enabled,
            "shareTokens": self.share_tokens,
        }
        if self.share_box is not None:
            d["shareBox"] = self.share_box
        if self.gist_id is not None:
            d["gistId"] = self.gist_id
        if self.share_url is not None:
            d["shareUrl"] = self.share_url
        if self.last_published_at is not None:
            d["lastPublishedAt"] = self.last_published_at
        if self.cloud_save_gist_id is not None:
            d["cloudSaveGistId"] = self.cloud_save_gist_id
        if self.last_cloud_sync_at is not None:
            d["lastCloudSyncAt"] = self.last_cloud_sync_at
        if self.abandoned_profiles:
            d["abandonedProfiles"] = [{"code": c, "secret": s} for c, s in self.abandoned_profiles]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "FriendShareConfig":
        raw_code = str(d.get("friendCode") or "").strip().upper()
        code = raw_code if _CODE_RE.match(raw_code) else generate_friend_code()
        raw_sec = str(d.get("deviceSecret") or "").strip()
        secret = raw_sec if len(raw_sec) >= 16 else generate_device_secret()
        return cls(
            nickname=str(d.get("nickname", "트레이너")),
            friend_code=code,
            device_secret=secret,
            gist_id=d.get("gistId"),
            share_url=d.get("shareUrl"),
            # An old autoPublish value says nothing about consent, so it is ignored
            sharing_enabled=d.get("sharingEnabled") is True,
            share_tokens=bool(d.get("shareTokens", False)),
            share_box=d["shareBox"] if isinstance(d.get("shareBox"), bool) else None,
            last_published_at=float(d["lastPublishedAt"]) if d.get("lastPublishedAt") is not None else None,
            cloud_save_gist_id=d.get("cloudSaveGistId"),
            last_cloud_sync_at=float(d["lastCloudSyncAt"]) if d.get("lastCloudSyncAt") is not None else None,
            abandoned_profiles=[
                (str(x["code"]), str(x["secret"]))
                for x in d.get("abandonedProfiles") or []
                if isinstance(x, dict) and x.get("code") and x.get("secret")
            ],
        )


@dataclass
class FriendEntry:
    id: str
    source_url: str
    gist_id: Optional[str] = None
    friend_code: Optional[str] = None
    is_visiting: bool = False
    cached_profile: Optional[FriendProfile] = None
    last_fetched_at: Optional[float] = None
    last_error: Optional[str] = None

    def to_dict(self) -> dict:
        d = {
            "id": self.id,
            "sourceUrl": self.source_url,
            "isVisiting": self.is_visiting,
        }
        if self.gist_id is not None:
            d["gistId"] = self.gist_id
        if self.friend_code is not None:
            d["friendCode"] = self.friend_code
        if self.cached_profile is not None:
            d["cachedProfile"] = self.cached_profile.to_dict()
        if self.last_fetched_at is not None:
            d["lastFetchedAt"] = self.last_fetched_at
        if self.last_error is not None:
            d["lastError"] = self.last_error
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "FriendEntry":
        cp = d.get("cachedProfile")
        return cls(
            id=str(d["id"]),
            source_url=str(d.get("sourceUrl", "")),
            gist_id=d.get("gistId"),
            friend_code=d.get("friendCode"),
            is_visiting=bool(d.get("isVisiting", False)),
            cached_profile=FriendProfile.from_dict(cp) if isinstance(cp, dict) else None,
            last_fetched_at=float(d["lastFetchedAt"]) if d.get("lastFetchedAt") is not None else None,
            last_error=d.get("lastError"),
        )


@dataclass(frozen=True)
class VisitingGuest:
    friend_id: str
    friend_nickname: str
    pet: FriendRoamingPet


def extract_gist_id(raw_input: str) -> Optional[str]:
    s = raw_input.strip()
    if not s:
        return None
    if _HEX_RE.match(s):
        return s.lower()
    try:
        parsed = urlparse(s)
    except Exception:
        return None
    host = (parsed.hostname or "").lower()
    if host in ("gist.github.com", "gist.githubusercontent.com"):
        for part in parsed.path.split("/"):
            if _HEX_RE.match(part):
                return part.lower()
    return None


def extract_friend_code(raw_input: str) -> Optional[str]:
    s = raw_input.strip()
    if not s:
        return None
    if "://" not in s and "/" not in s:
        upper = s.upper()
        if upper.startswith("PK-"):
            upper = upper[3:]
        cleaned = upper.replace("-", "").replace(" ", "")
        if _CODE_RE.match(cleaned):
            return cleaned
    try:
        parsed = urlparse(s)
        host = (parsed.hostname or "").lower()
        if "pokeroam-sync" in host:
            parts = [p for p in parsed.path.split("/") if p]
            if parts:
                return extract_friend_code(parts[-1])
    except Exception:
        pass
    return None


def normalized_source(raw_input: str) -> Optional[Tuple[str, Optional[str], Optional[str]]]:
    s = raw_input.strip()
    if not s:
        return None
    code = extract_friend_code(s)
    if code:
        return f"{WORKER_BASE_URL}/api/profile/{code}", None, code
    gid = extract_gist_id(s)
    if gid:
        return f"https://gist.github.com/{gid}", gid, None
    try:
        parsed = urlparse(s)
        if parsed.scheme in ("http", "https") and parsed.hostname:
            return s, None, None
    except Exception:
        pass
    return None


class FriendSyncService:
    def __init__(self, data_dir: Path) -> None:
        self._token_path = data_dir / "gist_token.txt"

    def load_token(self) -> str:
        try:
            if self._token_path.is_file():
                return self._token_path.read_text(encoding="utf-8").strip()
        except OSError:
            pass
        return ""

    def save_token(self, token: str) -> None:
        trimmed = token.strip()
        try:
            if not trimmed:
                if self._token_path.is_file():
                    self._token_path.unlink()
                return
            self._token_path.parent.mkdir(parents=True, exist_ok=True)
            self._token_path.write_text(trimmed, encoding="utf-8")
            try:
                os.chmod(self._token_path, 0o600)
            except OSError:
                pass
        except OSError:
            pass

    def publish_profile(
        self,
        profile: FriendProfile,
        existing_gist_id: Optional[str],
        token: str,
    ) -> Tuple[str, str]:
        clean_token = token.strip()
        if not clean_token:
            raise ValueError(L("GitHub 토큰(gist 권한)을 먼저 입력해 주세요.", "Please enter a GitHub token (gist scope) first."))

        profile_json = json.dumps(profile.to_dict(), ensure_ascii=False, indent=2, sort_keys=True)
        is_update = bool(existing_gist_id)
        url = (
            f"https://api.github.com/gists/{existing_gist_id}"
            if is_update
            else "https://api.github.com/gists"
        )
        payload: dict = {
            "description": f"PokeRoam Party Profile ({profile.nickname})",
            "files": {PROFILE_FILE_NAME: {"content": profile_json}},
        }
        if not is_update:
            payload["public"] = False

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            method="PATCH" if is_update else "POST",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {clean_token}",
                "Content-Type": "application/json",
                "User-Agent": "PokeRoam-Win/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                obj = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404 and is_update:
                return self.publish_profile(profile, None, clean_token)
            raise RuntimeError(L(f"네트워크 오류: HTTP {e.code}", f"Network error: HTTP {e.code}")) from e
        except Exception as e:
            raise RuntimeError(L(f"네트워크 오류: {e}", f"Network error: {e}")) from e

        gid = obj.get("id")
        if not gid:
            raise RuntimeError(L("PokeRoam 프로필 형식이 올바르지 않습니다.", "Invalid PokeRoam profile format."))
        share_url = obj.get("html_url") or f"https://gist.github.com/{gid}"
        return str(gid), str(share_url)

    def publish_to_worker(
        self,
        profile: FriendProfile,
        code: str,
        secret: str,
        may_take_new_code: bool = True,
    ) -> str:
        url = f"{WORKER_BASE_URL}/api/profile/{code}"
        body = json.dumps(profile.to_dict(), ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            method="PUT",
            headers={
                "Authorization": f"Bearer {secret}",
                "Content-Type": "application/json",
                "User-Agent": "PokeRoam-Win/1.8",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                resp.read()
            return code
        except urllib.error.HTTPError as e:
            if e.code == 403:
                if not may_take_new_code:
                    return code  # The code belongs to someone else, so nothing of mine is stored under it
                fresh = generate_friend_code()
                return self.publish_to_worker(profile, fresh, secret)
            raise RuntimeError(L(f"네트워크 오류: HTTP {e.code}", f"Network error: HTTP {e.code}")) from e
        except Exception as e:
            raise RuntimeError(L(f"네트워크 오류: {e}", f"Network error: {e}")) from e

    def fetch_trades(self, code: str, secret: str) -> dict:
        return self._trade_request(f"trades/{code}", secret, None)

    def change_trade(self, trade_id: str, action: str, code: str, secret: str, body: dict) -> dict:
        """Raises if there was no clear answer. The request may then have arrived or not."""
        return self._trade_request(f"trade/{trade_id}/{action}", secret, {"code": code, **body})

    def _trade_request(self, path: str, secret: str, body: Optional[dict]) -> dict:
        req = urllib.request.Request(
            f"{WORKER_BASE_URL}/api/{path}",
            data=None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8"),
            method="GET" if body is None else "POST",
            headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json", "User-Agent": "PokeRoam-Win/1.8"},
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return json.loads(e.read().decode("utf-8"))  # Says why the server refused

    def fetch_batch_from_worker(self, codes: List[str]) -> Dict[str, FriendProfile]:
        clean = list(dict.fromkeys(c.upper() for c in codes if c))[:20]
        if not clean:
            return {}
        url = f"{WORKER_BASE_URL}/api/profiles?codes={','.join(clean)}"
        req = urllib.request.Request(url, headers={"User-Agent": "PokeRoam-Win/1.8"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                obj = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise RuntimeError(L(f"네트워크 오류: HTTP {e.code}", f"Network error: HTTP {e.code}")) from e
        except Exception as e:
            raise RuntimeError(L(f"네트워크 오류: {e}", f"Network error: {e}")) from e
        raw_map = obj.get("profiles") if isinstance(obj, dict) else {}
        out: Dict[str, FriendProfile] = {}
        if isinstance(raw_map, dict):
            for k, v in raw_map.items():
                # One malformed profile must not stop the other friends from refreshing
                try:
                    out[str(k).upper()] = FriendProfile.from_dict(v)
                except (AttributeError, KeyError, OverflowError, TypeError, ValueError):
                    continue
        return out

    def fetch_profile(
        self, source_url: str, gist_id: Optional[str], friend_code: Optional[str] = None
    ) -> FriendProfile:
        code = friend_code or extract_friend_code(source_url)
        if code:
            req = urllib.request.Request(
                f"{WORKER_BASE_URL}/api/profile/{code}",
                headers={"User-Agent": "PokeRoam-Win/1.8"},
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    return FriendProfile.from_dict(json.loads(resp.read().decode("utf-8")))
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise RuntimeError(L(f"친구 코드를 찾을 수 없습니다 ({code})", f"Friend code not found ({code})")) from e
                raise RuntimeError(L(f"네트워크 오류: HTTP {e.code}", f"Network error: HTTP {e.code}")) from e
            except Exception as e:
                raise RuntimeError(L(f"네트워크 오류: {e}", f"Network error: {e}")) from e
        gid = gist_id or extract_gist_id(source_url)
        if gid:
            headers = {
                "Accept": "application/vnd.github+json",
                "User-Agent": "PokeRoam-Win/1.0",
            }
            tok = self.load_token()
            if tok:
                headers["Authorization"] = f"Bearer {tok}"
            req = urllib.request.Request(f"https://api.github.com/gists/{gid}", headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    obj = json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                raise RuntimeError(L(f"네트워크 오류: HTTP {e.code}", f"Network error: HTTP {e.code}")) from e
            except Exception as e:
                raise RuntimeError(L(f"네트워크 오류: {e}", f"Network error: {e}")) from e

            files = obj.get("files") or {}
            file_obj = files.get(PROFILE_FILE_NAME)
            if file_obj is None:
                for v in files.values():
                    if isinstance(v, dict) and str(v.get("filename", "")).endswith(".json"):
                        file_obj = v
                        break
            if not isinstance(file_obj, dict):
                raise RuntimeError(L("PokeRoam 프로필 형식이 올바르지 않습니다.", "Invalid PokeRoam profile format."))

            content = file_obj.get("content")
            if isinstance(content, str) and content.strip():
                return FriendProfile.from_dict(json.loads(content))
            raw_url = file_obj.get("raw_url")
            if isinstance(raw_url, str):
                with urllib.request.urlopen(raw_url, timeout=20) as r:
                    return FriendProfile.from_dict(json.loads(r.read().decode("utf-8")))
            raise RuntimeError(L("PokeRoam 프로필 형식이 올바르지 않습니다.", "Invalid PokeRoam profile format."))

        req = urllib.request.Request(source_url, headers={"User-Agent": "PokeRoam-Win/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return FriendProfile.from_dict(json.loads(resp.read().decode("utf-8")))
        except Exception as e:
            raise RuntimeError(L(f"URL 로드 실패: {e}", f"Failed to load URL: {e}")) from e

    # MARK: - Private Cloud Save Sync (Dedicated Secret Gist)

    def _find_cloud_save_gist_id(self, token: str) -> Optional[str]:
        req = urllib.request.Request(
            "https://api.github.com/gists?per_page=100",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "User-Agent": "PokeRoam-Win/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                arr = json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None
        if not isinstance(arr, list):
            return None
        for item in arr:
            files = item.get("files") if isinstance(item, dict) else None
            if isinstance(files, dict) and CLOUD_SAVE_FILE_NAME in files and item.get("id"):
                return str(item["id"])
        return None

    def push_cloud_save(
        self, state_json: str, existing_gist_id: Optional[str], token: str
    ) -> str:
        clean_token = token.strip()
        if not clean_token:
            raise ValueError(L("GitHub 토큰(gist 권한)을 먼저 입력해 주세요.", "Please enter a GitHub token (gist scope) first."))

        target_gid = existing_gist_id or self._find_cloud_save_gist_id(clean_token)
        is_update = bool(target_gid)
        url = (
            f"https://api.github.com/gists/{target_gid}"
            if is_update
            else "https://api.github.com/gists"
        )
        payload: dict = {
            "description": "PokeRoam Cloud Save (Private)",
            "files": {CLOUD_SAVE_FILE_NAME: {"content": state_json}},
        }
        if not is_update:
            payload["public"] = False

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            method="PATCH" if is_update else "POST",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {clean_token}",
                "Content-Type": "application/json",
                "User-Agent": "PokeRoam-Win/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                obj = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404 and is_update:
                return self.push_cloud_save(state_json, None, clean_token)
            raise RuntimeError(L(f"네트워크 오류: HTTP {e.code}", f"Network error: HTTP {e.code}")) from e
        except Exception as e:
            raise RuntimeError(L(f"네트워크 오류: {e}", f"Network error: {e}")) from e

        gid = obj.get("id")
        if not gid:
            raise RuntimeError(L("클라우드 백업 응답이 올바르지 않습니다.", "Invalid cloud backup response."))
        return str(gid)

    def pull_cloud_save(
        self, existing_gist_id: Optional[str], token: str
    ) -> Tuple[str, dict]:
        clean_token = token.strip()
        if not clean_token:
            raise ValueError(L("GitHub 토큰(gist 권한)을 먼저 입력해 주세요.", "Please enter a GitHub token (gist scope) first."))

        gid = existing_gist_id or self._find_cloud_save_gist_id(clean_token)
        if not gid:
            raise RuntimeError(L("클라우드에 저장된 백업(pokeroam_save.json)이 없습니다.", "No cloud backup (pokeroam_save.json) found."))

        req = urllib.request.Request(
            f"https://api.github.com/gists/{gid}",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {clean_token}",
                "User-Agent": "PokeRoam-Win/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                obj = json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            raise RuntimeError(L(f"백업 다운로드 실패: {e}", f"Failed to download backup: {e}")) from e

        files = obj.get("files") or {}
        file_obj = files.get(CLOUD_SAVE_FILE_NAME)
        if not isinstance(file_obj, dict):
            raise RuntimeError(L("백업 파일 형식이 올바르지 않습니다.", "Invalid backup file format."))
        content = file_obj.get("content")
        if isinstance(content, str) and not file_obj.get("truncated"):
            return gid, json.loads(content)
        raw_url = file_obj.get("raw_url")
        if isinstance(raw_url, str):
            with urllib.request.urlopen(raw_url, timeout=20) as r:
                return gid, json.loads(r.read().decode("utf-8"))
        raise RuntimeError(L("백업 파일 형식이 올바르지 않습니다.", "Invalid backup file format."))
