"""Seal a retained recovery rehearsal using AES-GCM and a separate Windows Credential Manager key."""
import argparse
import base64
import ctypes as ct
from ctypes import wintypes as wt
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import uuid
import zipfile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class Credential(ct.Structure):
    _fields_ = [("Flags",wt.DWORD),("Type",wt.DWORD),("TargetName",wt.LPWSTR),("Comment",wt.LPWSTR),
                ("LastWritten",wt.FILETIME),("CredentialBlobSize",wt.DWORD),("CredentialBlob",ct.c_void_p),
                ("Persist",wt.DWORD),("AttributeCount",wt.DWORD),("Attributes",ct.c_void_p),
                ("TargetAlias",wt.LPWSTR),("UserName",wt.LPWSTR)]


def credential_api():
    api = ct.WinDLL("Advapi32", use_last_error=True)
    api.CredWriteW.argtypes = [ct.POINTER(Credential),wt.DWORD]
    api.CredReadW.argtypes = [wt.LPCWSTR,wt.DWORD,wt.DWORD,ct.POINTER(ct.POINTER(Credential))]
    api.CredFree.argtypes = [ct.c_void_p]
    api.CredFree.restype = None
    return api


def retrieve(target):
    api = credential_api()
    pointer = ct.POINTER(Credential)()
    if not api.CredReadW(target,1,0,ct.byref(pointer)):
        raise ct.WinError(ct.get_last_error())
    try:
        return ct.string_at(pointer.contents.CredentialBlob,pointer.contents.CredentialBlobSize)
    finally:
        api.CredFree(pointer)


def seal(safety, evidence, destination, revision):
    if destination.exists():
        raise FileExistsError(destination)
    audit = json.loads(evidence.read_text(encoding="utf-8"))
    safety_data = safety.read_bytes()
    if hashlib.sha256(safety_data).hexdigest() != audit["safetySha256"] or audit["currentReplaced"] is not False:
        raise ValueError("Recovery hash or staging evidence mismatch")
    target = "CreateXP/StudioRecovery/" + str(uuid.uuid4())
    key = AESGCM.generate_key(bit_length=256)
    blob = ct.create_string_buffer(key)
    record = Credential(Type=1,TargetName=target,CredentialBlobSize=len(key),
                        CredentialBlob=ct.cast(blob,ct.c_void_p),Persist=2,UserName="Create XP Studio")
    if not credential_api().CredWriteW(ct.byref(record),0):
        raise ct.WinError(ct.get_last_error())
    archive = io.BytesIO()
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("safety.sqlite3",safety_data)
        bundle.writestr("recovery-evidence.json",evidence.read_bytes())
    nonce = os.urandom(12)
    context = {"format":"cxp-recovery-v1","keyTarget":target,"candidate":revision,
               "recorded":datetime.now(timezone.utc).isoformat(),"safetySha256":audit["safetySha256"],
               "evidenceSha256":hashlib.sha256(evidence.read_bytes()).hexdigest()}
    aad = json.dumps(context,sort_keys=True).encode()
    encrypted = AESGCM(key).encrypt(nonce,archive.getvalue(),aad)
    if AESGCM(retrieve(target)).decrypt(nonce,encrypted,aad) != archive.getvalue():
        raise ValueError("Credential readback or decryption failed")
    with destination.open("x",encoding="ascii",newline="\n") as output:
        json.dump({"context":context,"nonce":base64.b64encode(nonce).decode(),
                   "ciphertext":base64.b64encode(encrypted).decode()},output,sort_keys=True)


def verify(envelope, new_directory=None):
    package = json.loads(envelope.read_bytes())
    context = package["context"]
    data = AESGCM(retrieve(context["keyTarget"])).decrypt(base64.b64decode(package["nonce"]),
        base64.b64decode(package["ciphertext"]),json.dumps(context,sort_keys=True).encode())
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for filename,field in (("safety.sqlite3","safetySha256"),("recovery-evidence.json","evidenceSha256")):
            if hashlib.sha256(archive.read(filename)).hexdigest() != context[field]:
                raise ValueError("Invalid recovered file hash")
        if new_directory is not None:
            new_directory.mkdir(parents=False,exist_ok=False)
            for filename in ("safety.sqlite3","recovery-evidence.json"):
                with (new_directory/filename).open("xb") as output:
                    output.write(archive.read(filename))
    return context


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action",required=True)
    pack = commands.add_parser("seal")
    for name in ("safety","evidence","envelope"):
        pack.add_argument(name,type=Path)
    pack.add_argument("revision")
    commands.add_parser("verify").add_argument("envelope",type=Path)
    unpack = commands.add_parser("unseal")
    unpack.add_argument("envelope",type=Path)
    unpack.add_argument("new_directory",type=Path)
    args = parser.parse_args()
    if args.action=="seal":
        seal(args.safety,args.evidence,args.envelope,args.revision)
    print(json.dumps(verify(args.envelope,getattr(args,"new_directory",None)),indent=2))
