#!/usr/bin/env python3
"""Scan source and optionally reachable history; report rule names, never matched values."""
from pathlib import Path
import argparse
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
RULES={
    "personal-termux-home":re.compile(r"/data/(?:data/com\.termux|user/0/com\.termux)/files/home"),
    "personal-desktop-home":re.compile(r"/(?:Users|home)/[A-Za-z0-9_.-]+"),
    "private-network-address":re.compile(r"\b(?:10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+)\b"),
    "private-key-material":re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "github-token":re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,})\b"),
    "api-key-literal":re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
    "cloud-key-id":re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "long-access-token-url":re.compile(r"""https?://[^\s"'<>]+[?&]token=[A-Za-z0-9_-]{20,}"""),
    "bearer-literal":re.compile(r"(?i)bearer[ \t]+[A-Za-z0-9_.-]{24,}"),
    "lark-identity":re.compile(r"\bou_[0-9a-f]{24,}\b"),
}
FORBIDDEN_PARTS={".dsh","node_modules","profiles","runtimes","state","legacy-backup","generated-runit","__pycache__"}
FORBIDDEN_NAMES={"installation.json","fence.json",".env","good.json","last-run.json"}
FORBIDDEN_SUFFIXES=(".so",".node",".log",".bak",".tar",".tar.gz",".pem",".key",".pyc")

def inspect_text(label,text):
    issues=[]
    for number,line in enumerate(text.splitlines(),1):
        for name,pattern in RULES.items():
            if pattern.search(line):
                issues.append(f"{label}:{number}: {name}")
    return issues

def inspect_path(name):
    path=Path(name)
    if path.is_absolute() or ".." in path.parts:
        return [name+": unsafe-path"]
    if set(path.parts)&FORBIDDEN_PARTS or path.name in FORBIDDEN_NAMES or name.endswith(FORBIDDEN_SUFFIXES):
        return [name+": private-or-generated-artifact"]
    if path.name.startswith(".env") and not path.name.endswith(".example"):
        return [name+": environment-file"]
    return []

def candidates(root=ROOT):
    if (root/".git").exists():
        result=subprocess.run(["git","-C",str(root),"ls-files","-z","--cached","--others","--exclude-standard"],capture_output=True,check=True)
        return sorted(set(x.decode() for x in result.stdout.split(b"\0") if x))
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and p.relative_to(root).parts[0] not in (".git","build","dist",".review") and "__pycache__" not in p.relative_to(root).parts)

def scan(root=ROOT,history=False,strict_identity=False):
    issues=[];count=0
    for name in candidates(root):
        issues.extend(inspect_path(name))
        path=root/name
        if path.is_symlink():
            issues.append(name+": symlink-not-allowed")
            continue
        content=path.read_bytes();count+=1
        try:
            issues.extend(inspect_text(name,content.decode("utf-8")))
        except UnicodeDecodeError:
            issues.append(name+": non-text-source")
    if history:
        commits=subprocess.check_output(["git","-C",str(root),"rev-list","--all"],text=True).splitlines()
        for commit in commits:
            metadata=subprocess.check_output(["git","-C",str(root),"show","-s","--format=%an%n%ae%n%cn%n%ce%n%B",commit],text=True)
            issues.extend(inspect_text("commit-metadata",metadata))
            mails=subprocess.check_output(["git","-C",str(root),"show","-s","--format=%ae%n%ce",commit],text=True).splitlines()
            if strict_identity and any(mail != "review@localhost" for mail in mails):
                issues.append("commit-metadata: non-review-identity")
            entries=subprocess.check_output(["git","-C",str(root),"ls-tree","-r","--name-only","-z",commit]).split(b"\0")
            for entry in entries:
                if not entry:
                    continue
                name=entry.decode()
                issues.extend(inspect_path(name))
                blob=subprocess.check_output(["git","-C",str(root),"show",commit+":"+name])
                try:
                    issues.extend(inspect_text("history/"+name,blob.decode("utf-8")))
                except UnicodeDecodeError:
                    issues.append("history/"+name+": non-text-source")
    return count,sorted(set(issues))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--history",action="store_true")
    p.add_argument("--strict-review-identity",action="store_true",help="Anonymous export policy only; normal public contributors may retain their identity")
    args=p.parse_args()
    count,issues=scan(history=args.history,strict_identity=args.strict_review_identity)
    if issues:
        print("\n".join(issues),file=sys.stderr);sys.exit(1)
    print(f"PASS publication scan: {count} text source files; no configured rule matched")
