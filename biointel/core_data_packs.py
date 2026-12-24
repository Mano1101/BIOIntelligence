"""Manifest-driven optional reference-data downloads with budget and checksum checks."""
from __future__ import annotations
import hashlib, json, shutil, urllib.request
from pathlib import Path

DEFAULT_BUDGET_GB=30.0
class DataPackManager:
    def __init__(self, root: str|Path, budget_gb: float=DEFAULT_BUDGET_GB):
        self.root=Path(root).expanduser().resolve(); self.root.mkdir(parents=True,exist_ok=True)
        self.budget_bytes=int(float(budget_gb)*1024**3)
        if self.budget_bytes<=0: raise ValueError("Storage budget must be positive.")
    @staticmethod
    def load_manifest(path: str|Path) -> list[dict]:
        data=json.loads(Path(path).read_text(encoding="utf-8"))
        packs=data.get("packs") if isinstance(data,dict) else data
        if not isinstance(packs,list): raise ValueError("Manifest must contain a packs list.")
        for p in packs:
            for key in ("id","version","url","size_bytes","sha256","license"):
                if key not in p: raise ValueError(f"Data pack entry missing {key}.")
            if int(p["size_bytes"])<0 or len(str(p["sha256"]))!=64: raise ValueError(f"Invalid size/checksum for {p['id']}.")
        return packs
    def usage(self) -> dict:
        used=sum(p.stat().st_size for p in self.root.rglob("*") if p.is_file() and not p.name.endswith(".download"))
        free=shutil.disk_usage(self.root).free
        return {"root":str(self.root),"used_bytes":used,"budget_bytes":self.budget_bytes,"budget_remaining_bytes":max(0,self.budget_bytes-used),"filesystem_free_bytes":free,"budget_percent_used":round(100*used/self.budget_bytes,2)}
    def install(self, pack: dict, timeout: int=120) -> dict:
        name=Path(str(pack["id"])).name
        if name!=str(pack["id"]) or name in {".",".."}: raise ValueError("Unsafe pack id.")
        size=int(pack["size_bytes"]); current=self.usage()
        if size>current["budget_remaining_bytes"]: raise OSError("Pack exceeds configured data-cache budget.")
        if size>current["filesystem_free_bytes"]: raise OSError("Insufficient filesystem free space.")
        dest=self.root/name/str(pack["version"]); dest.parent.mkdir(parents=True,exist_ok=True)
        target=dest.with_suffix(dest.suffix+".download")
        req=urllib.request.Request(pack["url"],headers={"User-Agent":"BIOINTELLIGENCE-data-pack-manager/1.0"})
        h=hashlib.sha256(); total=0
        try:
            with urllib.request.urlopen(req,timeout=timeout) as response, target.open("wb") as out:
                while True:
                    chunk=response.read(1024*1024)
                    if not chunk: break
                    total+=len(chunk)
                    if total>size or total>self.usage()["budget_remaining_bytes"]: raise OSError("Download exceeded declared size or remaining budget.")
                    h.update(chunk); out.write(chunk)
            if total!=size: raise ValueError(f"Downloaded size mismatch: expected {size}, got {total}.")
            if h.hexdigest().lower()!=str(pack["sha256"]).lower(): raise ValueError("SHA-256 checksum mismatch.")
            dest.parent.mkdir(parents=True,exist_ok=True); target.replace(dest)
        except Exception:
            target.unlink(missing_ok=True); raise
        return {"id":name,"version":str(pack["version"]),"path":str(dest),"size_bytes":total,"sha256":h.hexdigest(),"license":pack["license"],"status":"downloaded_and_verified"}
