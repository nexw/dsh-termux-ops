#!/usr/bin/env python3
"""Release trust checks and offline bootstrap regression tests; synthetic assets only."""
import argparse
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import tarfile
import unittest
from unittest.mock import patch
import distribution as dist
import install

ROOT=Path(__file__).resolve().parent

class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix="dsh-distribution-")
        self.root=Path(self.temp.name)
        self.binary=self.root/dist.FENCE_NAME
        elf=bytearray(64);elf[:6]=b"\x7fELF\x02\x01";struct.pack_into("<HH",elf,16,3,183)
        self.binary.write_bytes(elf)
        self.source=ROOT/"native/fence/dsh-fence.c"
        self.metadata=self.root/dist.META_NAME
        self.info={"format":1,"source_commit":"a"*40,"sha256":dist.digest(self.binary),
                   "source_sha256":dist.digest(self.source),
                   "target":{"os":"android","arch":"aarch64","libc":"bionic","min_api":28}}
        self.save()
    def tearDown(self):
        self.temp.cleanup()
    def save(self):
        self.metadata.write_text(json.dumps(self.info))
    def validate(self,api=35):
        return dist.validate_fence(self.binary,self.metadata,self.source,host_api=api)
    def test_supported_metadata(self):
        self.assertEqual(self.validate()["target"]["min_api"],28)
    def test_modified_binary_fails_checksum(self):
        self.binary.write_bytes(self.binary.read_bytes()+b"changed")
        with self.assertRaisesRegex(ValueError,"SHA-256"):self.validate()
    def test_wrong_arch_fails_even_with_matching_hash(self):
        blob=bytearray(self.binary.read_bytes());struct.pack_into("<H",blob,18,62)
        self.binary.write_bytes(blob);self.info["sha256"]=dist.digest(self.binary);self.save()
        with self.assertRaisesRegex(ValueError,"AArch64"):self.validate()
    def test_wrong_source_is_rejected(self):
        self.info["source_sha256"]="0"*64;self.save()
        with self.assertRaisesRegex(ValueError,"source"):self.validate()
    def test_old_api_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"API 28"):self.validate(api=27)
    def test_linux_libc_metadata_is_rejected(self):
        self.info["target"]["libc"]="glibc";self.save()
        with self.assertRaisesRegex(ValueError,"target"):self.validate()
    def test_loader_delimiter_paths_rejected(self):
        for value in ("/synthetic/has space","/synthetic/has:colon","/synthetic/has\nnewline"):
            with self.assertRaises(ValueError):dist.fence_path(value)
    def assets(self,unsafe=False):
        assets=self.root/"assets";assets.mkdir()
        archive=assets/"dsh-termux-ops-v0.1.0.tar.gz"
        manifest=json.loads((ROOT/"source-manifest.json").read_text())["files"]
        with tarfile.open(archive,"w:gz") as tar:
            for name in manifest:
                tar.add(ROOT/name,arcname=name,recursive=False)
            payload=json.dumps({"version":"v0.1.0","source_commit":"a"*40}).encode()
            entry=tarfile.TarInfo("release.json");entry.size=len(payload)
            tar.addfile(entry,io.BytesIO(payload))
            if unsafe:
                entry=tarfile.TarInfo("../escape");entry.size=1;tar.addfile(entry,io.BytesIO(b"x"))
        (assets/"SHA256SUMS").write_text(dist.digest(archive)+"  "+archive.name+"\n")
        return assets
    def bootstrap(self,assets,*extra):
        return subprocess.run(["bash",str(ROOT/"install.sh"),"--fence","none",*extra],
                env=dict(os.environ,DSH_INSTALL_ASSET_DIR=str(assets)),
                text=True,capture_output=True,timeout=30)
    def checkout(self):
        source=self.root/"checkout";source.mkdir();(source/".git").mkdir()
        (source/"package.json").write_text("{}")
        return source
    def test_offline_bootstrap_apply(self):
        source=self.checkout();ops=self.root/"ops";commands=self.root/"commands"
        result=self.bootstrap(self.assets(),"--source-repo",str(source),"--ops-home",str(ops),
                "--bin-dir",str(commands),"--data-home",str(self.root/"data"),"--apply")
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue((commands/"dsh-update").is_file())
        self.assertFalse((ops/"current").exists())
        self.assertFalse((self.root/"data").exists())
        self.assertFalse((ops/"build/dsh-fence.so").exists())
    def test_bootstrap_checksum_failure_installs_nothing(self):
        assets=self.assets();archive=assets/"dsh-termux-ops-v0.1.0.tar.gz"
        archive.write_bytes(archive.read_bytes()+b"corruption")
        result=self.bootstrap(assets,"--source-repo",str(self.checkout()),"--apply")
        self.assertNotEqual(result.returncode,0)
        self.assertIn("SHA-256",result.stderr)
    def test_archive_traversal_rejected(self):
        result=self.bootstrap(self.assets(unsafe=True))
        self.assertNotEqual(result.returncode,0);self.assertIn("Unsafe",result.stderr)
        self.assertFalse((self.root/"escape").exists())
    def test_prebuilt_smoke_failure_does_not_publish(self):
        source=self.checkout()
        args=argparse.Namespace(source_repo=source,ops_home=self.root/"ops",bin_dir=self.root/"commands",
                state_home=None,data_home=self.root/"data",service="fixture",prefix=Path("/synthetic/prefix"),
                disable_hooks=False,fence="prebuilt",fence_binary=self.binary,fence_metadata=self.metadata)
        with patch.object(install,"android_host",return_value=35),patch.object(dist,"android_host",return_value=35):
            config=install.plan(args)
            with patch.object(install,"smoke_fence",side_effect=subprocess.CalledProcessError(9,["fixture"])):
                with self.assertRaises(subprocess.CalledProcessError):
                    install.apply(config,self.binary,self.metadata)
        self.assertFalse((self.root/"ops").exists());self.assertFalse((self.root/"commands").exists())

if __name__=="__main__":
    unittest.main(verbosity=2)
