"""Klient portálu control.atrea.eu (RD5)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import re
import secrets
from typing import Any
from urllib.parse import unquote
from xml.etree import ElementTree as ET

import aiohttp
from yarl import URL

from .const import BASE_URL, DEFAULT_VERSION, SESSION_WAIT

TIMEOUT = aiohttp.ClientTimeout(total=60, connect=10)


class AtreaError(Exception):
    """Obecná chyba. Zprávy nikdy neobsahují adresy, protože v nich je relace."""


class AtreaAuthError(AtreaError):
    """Portál odmítl jméno nebo heslo."""


class AtreaSessionError(AtreaError):
    """Relace s jednotkou neplatí a je potřeba ji navázat znovu."""


@dataclass(slots=True)
class AtreaUnit:
    """Jednotka v účtu."""

    ident: str
    row: str
    title: str
    version: str


@dataclass(slots=True)
class LayoutItem:
    """Položka uživatelské obrazovky jednotky."""

    register: str
    title: str
    options: str
    display: str
    change: str


@dataclass(slots=True)
class AtreaLayout:
    """Popis obrazovky a texty, které si drží jednotka sama."""

    items: list[LayoutItem] = field(default_factory=list)
    options: dict[str, dict[str, str]] = field(default_factory=dict)
    texts: dict[str, str] = field(default_factory=dict)

    def find(self, title: str) -> LayoutItem | None:
        """První položka s názvem a platným registrem."""
        for item in self.items:
            if item.title == title and re.fullmatch(r"[A-Z]\d{5}", item.register):
                return item
        return None


@dataclass(slots=True)
class AtreaData:
    """Jedno načtení."""

    timestamp: str
    registers: dict[str, int]


@dataclass(slots=True, frozen=True)
class PowerControl:
    """Registry pro zápis výkonu, jak je popisuje sama jednotka."""

    target: str
    schedule: str


def find_power_control(
    layout: AtreaLayout, registers: dict[str, int]
) -> PowerControl | None:
    """Povolit zápis jen u známého tvaru povelu a přímého řízení výkonu."""
    item = layout.find("$currentPower")
    if item is None or registers.get("H10510") != 0:
        return None
    found = re.search(
        r"send2Unit\(getUrlPar\('(H\d{5})',val\)\+\(values\.(H\d{5})==1\?"
        r"'&'\+getUrlPar\('(H\d{5})',2\):''\)\);",
        re.sub(r"\s+", "", item.change),
    )
    if not found or found[2] != found[3]:
        return None
    if found[1] not in registers or found[2] not in registers:
        return None
    return PowerControl(found[1], found[2])


def parse_xml(body: str) -> ET.Element:
    """Rozebrat XML bez DTD a entit."""
    text = body.strip().lstrip("\ufeff")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise AtreaError("Portál vrátil nečekaný dokument")
    try:
        return ET.fromstring(text.encode())
    except ET.ParseError:
        raise AtreaError("Portál vrátil nečitelnou odpověď") from None


def decode_text(value: str) -> str:
    """Převést zápis %u010D na písmeno."""
    return re.sub(r"%u([0-9A-Fa-f]{4})", lambda m: chr(int(m[1], 16)), value)


def parse_layout(layout: ET.Element, texts: ET.Element | None) -> AtreaLayout:
    """Vytáhnout z popisu obrazovky položky a číselníky."""
    result = AtreaLayout()
    content = layout.findall(".//body/content//i")
    if not content:
        raise AtreaError("Jednotka neposlala popis obrazovky")
    for node in content:
        if not node.get("title") or not node.get("id"):
            continue
        result.items.append(
            LayoutItem(
                register=node.get("id", ""),
                title=node.get("title", ""),
                options=node.get("options", ""),
                display=node.findtext("displayval") or "",
                change=node.findtext("onchange") or "",
            )
        )
    for option in layout.findall(".//options/op"):
        if key := option.get("id"):
            result.options[key] = {
                i.get("id", ""): i.get("title", "") for i in option.findall("i")
            }
    if texts is not None:
        for node in texts.findall(".//texts/i"):
            if node.get("id"):
                result.texts[node.get("id", "")] = decode_text(node.get("value", ""))
    return result


def parse_data(root: ET.Element) -> AtreaData:
    """Vytáhnout registry."""
    if root.tag != "RD5WEB" or root.find("RD5") is None:
        raise AtreaSessionError("Relace s jednotkou skončila")
    registers: dict[str, int] = {}
    for node in root.findall("./RD5/*/O"):
        name, value = node.get("I", ""), node.get("V", "")
        if re.fullmatch(r"[A-Z]\d+", name) and re.fullmatch(r"\d+", value):
            registers[name] = int(value)
    if not registers:
        raise AtreaSessionError("Jednotka neposlala žádné hodnoty")
    return AtreaData((root.get("t") or "").strip(), registers)


class AtreaClient:
    """Přihlášení k účtu, relace s jednotkou a čtení hodnot."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        username: str,
        password: str,
        *,
        base_url: str = BASE_URL,
        session_wait: float = SESSION_WAIT,
        poll_interval: float = 2,
    ) -> None:
        self._http = session
        self._username = username
        self._password = password
        self._base = base_url
        self._wait = session_wait
        self._poll = poll_interval
        self._php: str | None = None
        self._user: str | None = None
        self._sid: str | None = None
        self._version = DEFAULT_VERSION

    @property
    def has_session(self) -> bool:
        """Je navázaná relace s jednotkou."""
        return self._sid is not None

    def drop_session(self) -> None:
        """Zapomenout relaci, příště se naváže nová."""
        self._sid = None

    async def _call(self, method: str, path: str | URL, **kwargs: Any) -> str:
        try:
            async with self._http.request(
                method,
                path if isinstance(path, URL) else self._base + path,
                timeout=TIMEOUT,
                allow_redirects=False,
                **kwargs,
            ) as response:
                body = await response.text(errors="replace")
                status = response.status
                if path == "" and (cookie := response.cookies.get("PHPSESSID")):
                    self._php = cookie.value
        except (aiohttp.ClientError, TimeoutError):
            raise AtreaError("Portál Atrea neodpovídá") from None
        if status in (401, 403):
            raise AtreaSessionError("Portál relaci odmítl")
        if status >= 400 or (300 <= status and path != ""):
            raise AtreaError(f"Portál vrátil chybu {status}")
        return body

    async def _portal(
        self, path: str, params: dict[str, Any], method: str = "GET", data: Any = None
    ) -> ET.Element:
        body = await self._call(
            method,
            path,
            params={**params, "_ts": secrets.token_hex(4)},
            data=data,
            headers={"Cookie": f"PHPSESSID={self._php}", "App-name": "rd5Control"},
        )
        return parse_xml(body)

    async def async_login(self) -> None:
        """Přihlásit účet."""
        self._php = self._user = self._sid = None
        body = await self._call(
            "POST",
            "",
            params={"action": "login"},
            data={"username": self._username, "password": self._password},
        )
        if 'id="loginFrm"' in body:
            raise AtreaAuthError("Portál odmítl jméno nebo heslo")
        if not self._php:
            raise AtreaError("Portál nevrátil přihlášení")
        root = await self._portal("core/core.php", {"action": "init"})
        client = root.find("client")
        if client is None or client.get("id", "0") in ("", "0"):
            raise AtreaAuthError("Portál účet nepustil dál")
        self._user = client.get("id")

    async def async_units(self) -> list[AtreaUnit]:
        """Jednotky v účtu."""
        root = await self._portal(
            "_data/data.php",
            {
                "Sync": "1",
                "action": "getdata",
                "rH": "",
                "rE": "",
                "table": "userUnits",
                "ds": "rd5",
            },
        )
        units = []
        for row in root.findall("./data/table/i"):
            record = await self._portal(
                "_data/data.php",
                {
                    "Sync": "1",
                    "action": "getrecord",
                    "id": row.get("unit", ""),
                    "table": "units",
                    "ds": "rd5",
                },
            )
            info = record.find("./datarecord/table/i")
            if info is None or not info.get("ident"):
                continue
            units.append(
                AtreaUnit(
                    ident=info.get("ident", ""),
                    row=row.get("id", ""),
                    title=decode_text(unquote(row.get("title") or "Rekuperace")),
                    version=info.get("package") or "",
                )
            )
        return units

    async def _query_sid(self, ident: str) -> str:
        root = await self._portal(
            "apps/rd5Control/handle.php",
            {
                "Sync": "1",
                "action": "unitQuery",
                "query": "loged",
                "user": self._user,
                "unit": ident,
            },
        )
        login = root.find("login")
        if login is None:
            raise AtreaError("Portál nevrátil stav jednotky")
        if (version := login.get("ver", "")).isdigit():
            self._version = version.zfill(9)
        return login.get("sid") or "0"

    async def async_connect(self, ident: str) -> None:
        """Přihlásit účet a navázat relaci s jednotkou."""
        await self.async_login()
        unit = next((u for u in await self.async_units() if u.ident == ident), None)
        if unit is None:
            raise AtreaError("Jednotka už v účtu není")
        if unit.version.isdigit():
            self._version = unit.version.zfill(9)
        sid = await self._query_sid(ident)
        if sid == "0":
            answer = await self._portal(
                "apps/rd5Control/handle.php",
                {
                    "Sync": "1",
                    "action": "unitLogin",
                    "user": self._user,
                    "unit": ident,
                    "table": "userUnits",
                    "idPwd": unit.row,
                },
                method="POST",
                data={"comm": "config/login.cgi?magic="},
            )
            if answer.find("sended") is None:
                raise AtreaError("Portál nepředal přihlášení jednotce")
            deadline = asyncio.get_running_loop().time() + self._wait
            while (sid := await self._query_sid(ident)) == "0":
                if asyncio.get_running_loop().time() >= deadline:
                    raise AtreaError("Jednotka se zatím neozvala")
                await asyncio.sleep(self._poll)
        self._sid = sid

    async def _unit(self, ident: str, target: str, **extra: str) -> ET.Element:
        if self._sid is None:
            raise AtreaSessionError("Relace s jednotkou není navázaná")
        body = await self._call(
            "GET",
            "comm/sw/unit.php",
            params={
                "_user": self._user,
                "_unit": ident,
                "auth": self._sid,
                "ver": self._version,
                "_t": target,
                **extra,
            },
        )
        return parse_xml(body)

    async def async_write(self, ident: str, values: dict[str, int]) -> None:
        """Zapsat registry jedním požadavkem. Nikdy se sám neopakuje."""
        if self._sid is None:
            raise AtreaSessionError("Relace s jednotkou není navázaná")
        commands = "&".join(f"{name}{value:05d}" for name, value in values.items())
        url = URL(self._base + "comm/sw/unit.php").with_query(
            {
                "_user": self._user,
                "_unit": ident,
                "auth": self._sid,
                "ver": self._version,
                "_t": "config/xml.cgi",
                "_w": "1",
            }
        )
        # Povel je jen název parametru bez rovnítka, stejně ho posílá portál.
        await self._call("GET", URL(f"{url}&{commands}", encoded=True))

    async def async_layout(self, ident: str) -> AtreaLayout:
        """Popis obrazovky. Texty jsou navíc, bez nich se obejdeme."""
        layout = await self._unit(ident, "lang/userCtrl.xml", _async="1")
        try:
            texts = await self._unit(ident, "config/texts.xml")
        except AtreaError:
            texts = None
        return parse_layout(layout, texts)

    async def async_data(self, ident: str) -> AtreaData:
        """Aktuální registry."""
        return parse_data(await self._unit(ident, "config/xml.xml"))
