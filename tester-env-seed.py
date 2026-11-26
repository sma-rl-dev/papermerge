#!/usr/bin/env python3
"""Deterministic minimal seed for the papermerge prospect stack.

Theme: small-business office archive ("Harbor Lane").
Creates, idempotently (safe to re-run; existing titles/names are reused):
  - folder hierarchy under admin home: Finance/{Invoices,Receipts}, Contracts,
    HR Onboarding (intentionally empty edge case)
  - tags: invoices, receipts, contracts, tax-2025
  - custom fields: Vendor (text), Total (monetary)
  - document types: Invoice (Vendor+Total), Contract, Receipt
  - 5 documents with deterministic generated single-page PDFs (ocr=false,
    no OCR dependence), folder placement, tags, document types and
    invoice custom-field values
  - second user marco / marco@tester-env.local (non-superuser)

Usage: ./tester-env seed   (runs this script against the local stack)
Stdlib only. All names/counts are fixed; see tester-env-seed.json.
"""
import http.client
import io
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

BASE = "http://localhost:8092"
ADMIN_USER = "admin"
ADMIN_PASSWORD = "TesterEnv123!"

FOLDERS = ["Finance", "Contracts", "HR Onboarding"]
SUBFOLDERS = {"Finance": ["Invoices", "Receipts"]}
TAGS = ["invoices", "receipts", "contracts", "tax-2025"]
CUSTOM_FIELDS = [("Vendor", "text"), ("Total", "monetary")]
DOC_TYPES = {"Invoice": ["Vendor", "Total"], "Contract": [], "Receipt": []}
DOCUMENTS = [
    {
        "title": "City Power bill - November 2025",
        "folder": ("Finance", "Invoices"),
        "tags": ["invoices"],
        "doc_type": "Invoice",
        "custom_fields": {"Vendor": "City Power & Light", "Total": "184.20"},
    },
    {
        "title": "Northwind Telecom invoice - December 2025",
        "folder": ("Finance", "Invoices"),
        "tags": ["invoices", "tax-2025"],
        "doc_type": "Invoice",
        "custom_fields": {"Vendor": "Northwind Telecom", "Total": "89.99"},
    },
    {
        "title": "Bayview receipt - standing desk",
        "folder": ("Finance", "Receipts"),
        "tags": ["receipts"],
        "doc_type": "Receipt",
        "custom_fields": {},
    },
    {
        "title": "Greenfield Accounting engagement letter 2026",
        "folder": ("Contracts",),
        "tags": ["contracts"],
        "doc_type": "Contract",
        "custom_fields": {},
    },
    {
        # long-title edge case (still realistic)
        "title": "Harbor Lane Insurance policy renewal 2026-2031 with extended liability coverage",
        "folder": ("Contracts",),
        "tags": ["contracts"],
        "doc_type": "Contract",
        "custom_fields": {},
    },
]
SECOND_USER = {
    "username": "marco",
    "email": "marco@tester-env.local",
    "password": "TesterEnv123!",
}


def pdf_bytes(title):
    esc = title.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content = "BT /F1 14 Tf 40 750 Td (%s) Tj ET" % esc
    objs = [
        "1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj",
        "2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj",
        "3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        "/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj",
        "4 0 obj << /Length %d >> stream\n%s\nendstream endobj"
        % (len(content.encode()), content),
        "5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offs = [0]
    for o in objs:
        offs.append(out.tell())
        out.write(o.encode() + b"\n")
    x = out.tell()
    out.write(("xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)).encode())
    for o in offs[1:]:
        out.write(("%010d 00000 n \n" % o).encode())
    out.write(
        ("trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF"
         % (len(objs) + 1, x)).encode()
    )
    return out.getvalue()


class Seed:
    def __init__(self, base, token):
        self.base = base
        self.auth = {"Authorization": "Bearer %s" % token}
        self.created = {"folders": 0, "tags": 0, "custom_fields": 0,
                        "doc_types": 0, "documents": 0, "users": 0}
        self.reused = dict(self.created)

    def req(self, method, path, body=None, raw=None, ctype=None):
        data = raw if raw is not None else (
            json.dumps(body).encode() if body is not None else None)
        headers = dict(self.auth)
        if ctype:
            headers["Content-Type"] = ctype
        elif body is not None:
            headers["Content-Type"] = "application/json"
        try:
            r = urllib.request.urlopen(
                urllib.request.Request(self.base + path, method=method,
                                       headers=headers), data=data)
            payload = r.read()
            return r.status, json.loads(payload) if payload else None
        except urllib.error.HTTPError as e:
            raise RuntimeError("%s %s -> HTTP %s: %s" % (
                method, path, e.code, e.read().decode()[:500]))

    def get(self, path):
        return self.req("GET", path)[1]

    def children(self, folder_id):
        return self.get("/api/nodes/%s" % folder_id)["items"]

    def child_map(self, folder_id):
        return {i["title"]: i for i in self.children(folder_id)}

    def ensure_folder(self, title, parent_id):
        existing = self.child_map(parent_id).get(title)
        if existing and existing["ctype"] == "folder":
            self.reused["folders"] += 1
            return existing
        _, node = self.req("POST", "/api/nodes/",
                           {"title": title, "ctype": "folder",
                            "parent_id": parent_id})
        self.created["folders"] += 1
        return node

    def ensure_tag(self, name):
        for t in self.get("/api/tags/")["items"]:
            if t["name"] == name:
                self.reused["tags"] += 1
                return t
        _, tag = self.req("POST", "/api/tags/", {"name": name})
        self.created["tags"] += 1
        return tag

    def ensure_custom_field(self, name, ftype):
        for cf in self.get("/api/custom-fields/")["items"]:
            if cf["name"] == name:
                self.reused["custom_fields"] += 1
                return cf
        _, cf = self.req("POST", "/api/custom-fields/",
                         {"name": name, "type": ftype})
        self.created["custom_fields"] += 1
        return cf

    def ensure_doc_type(self, name, cf_ids):
        for dt in self.get("/api/document-types/")["items"]:
            if dt["name"] == name:
                self.reused["doc_types"] += 1
                return dt
        _, dt = self.req("POST", "/api/document-types/",
                         {"name": name, "path_template": None,
                          "custom_field_ids": cf_ids})
        self.created["doc_types"] += 1
        return dt

    def ensure_user(self, spec):
        for u in self.get("/api/users/all"):
            if u["username"] == spec["username"]:
                self.reused["users"] += 1
                return u
        _, user = self.req("POST", "/api/users/",
                           {"username": spec["username"],
                            "email": spec["email"],
                            "password": spec["password"],
                            "is_superuser": False, "is_active": True,
                            "role_ids": [], "group_ids": []})
        self.created["users"] += 1
        return user

    def upload_pdf(self, doc_id, title):
        pdf = pdf_bytes(title)
        boundary = "SEED" + uuid.uuid4().hex
        body = (("--%s\r\nContent-Disposition: form-data; name=\"file\"; "
                 "filename=\"doc.pdf\"\r\nContent-Type: application/pdf\r\n\r\n"
                 % boundary).encode() + pdf +
                ("\r\n--%s--\r\n" % boundary).encode())
        u = urllib.parse.urlparse(self.base)
        conn = http.client.HTTPConnection(u.hostname, u.port)
        conn.request("POST", "/api/documents/%s/upload" % doc_id, body,
                     dict(self.auth, **{"Content-Type":
                          "multipart/form-data; boundary=%s" % boundary}))
        resp = conn.getresponse()
        payload = resp.read()
        if resp.status != 200:
            raise RuntimeError("upload %s -> HTTP %s: %s" % (
                doc_id, resp.status, payload[:500]))

    def ensure_document(self, spec, type_ids):
        parent_id = spec["_parent_id"]
        existing = self.child_map(parent_id).get(spec["title"])
        if existing and existing["ctype"] == "document":
            self.reused["documents"] += 1
            doc_id = existing["id"]
        else:
            _, node = self.req("POST", "/api/nodes/",
                               {"title": spec["title"], "ctype": "document",
                                "parent_id": parent_id, "ocr": False})
            self.created["documents"] += 1
            doc_id = node["id"]
            self.upload_pdf(doc_id, spec["title"])
        # tags, type and custom fields are set (idempotent replace) every run
        self.req("POST", "/api/nodes/%s/tags" % doc_id, spec["tags"])
        self.req("PATCH", "/api/documents/%s/type" % doc_id,
                 {"document_type_id": type_ids[spec["doc_type"]]})
        if spec["custom_fields"]:
            self.req("PATCH", "/api/documents/%s/custom-fields" % doc_id,
                     [{"key": k, "value": v}
                      for k, v in spec["custom_fields"].items()])
        return doc_id


def main():
    base = sys.argv[1] if len(sys.argv) > 1 else BASE
    user = sys.argv[2] if len(sys.argv) > 2 else ADMIN_USER
    password = sys.argv[3] if len(sys.argv) > 3 else ADMIN_PASSWORD
    token = json.load(urllib.request.urlopen(urllib.request.Request(
        base + "/api/token",
        data=json.dumps({"username": user,
                         "password": password}).encode(),
        headers={"Content-Type": "application/json"})))["access_token"]
    s = Seed(base, token)
    me = s.get("/api/users/me")
    home = me["home_folder_id"]

    top = {}
    for name in FOLDERS:
        top[name] = s.ensure_folder(name, home)["id"]
    subs = {}
    for parent, kids in SUBFOLDERS.items():
        for kid in kids:
            subs[(parent, kid)] = s.ensure_folder(kid, top[parent])["id"]

    for name in TAGS:
        s.ensure_tag(name)
    cf_ids = {}
    for name, ftype in CUSTOM_FIELDS:
        cf_ids[name] = s.ensure_custom_field(name, ftype)["id"]
    type_ids = {}
    for name, cf_names in DOC_TYPES.items():
        type_ids[name] = s.ensure_doc_type(
            name, [cf_ids[c] for c in cf_names])["id"]

    def parent_id_of(path):
        if len(path) == 1:
            return top[path[0]]
        return subs[(path[0], path[1])]

    for spec in DOCUMENTS:
        spec = dict(spec)
        spec["_parent_id"] = parent_id_of(spec["folder"])
        s.ensure_document(spec, type_ids)

    s.ensure_user(SECOND_USER)
    print("seed ok: created=%s reused=%s" % (
        json.dumps(s.created, sort_keys=True),
        json.dumps(s.reused, sort_keys=True)))


if __name__ == "__main__":
    main()
