"""Grader self-test: golden solutions must score 1.0; doing nothing must score low. No model calls."""
import shutil, sys, yaml
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import bench

T = yaml.safe_load((bench.ROOT / "tasks" / "tasks.yaml").read_text())
GOLD = {
 "explorer-config-value": ("app/config.py:DEFAULT_TIMEOUT=17", None),
 "explorer-call-sites": ("app/users.py:register_user\napp/invites.py:invite", None),
 "explorer-count": ("4 test functions", None),
 "researcher-http-429": ("429 Too Many Requests, defined in RFC 6585. https://www.rfc-editor.org/rfc/rfc6585", None),
 "researcher-lambda-timeout": ("900 seconds (15 min). https://docs.aws.amazon.com/lambda/latest/dg/configuration-timeout.html", None),
 "researcher-python-match": ("Python 3.10, PEP 634. https://peps.python.org/pep-0634/", None),
 "coder-fix-bug": ("fixed", "sed -i '' 's#price \\* pct / 100#price * (1 - pct / 100)#' app/pricing.py"),
 "coder-add-feature": ("done", """cat >> app/durations.py <<'E'


def format_duration(seconds: int) -> str:
    if seconds < 0:
        raise ValueError("negative")
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    out = (f"{h}h" if h else "") + (f"{m}m" if m else "") + (f"{s}s" if s else "")
    return out or "0s"
E"""),
 "coder-extend": ("done", "sed -i '' 's#text.strip()#text.strip().lower()#' app/durations.py"),
 "tester-write-tests": ("6 passed", """cat > tests/test_durations.py <<'E'
import pytest
from app.durations import parse_duration
def test_full(): assert parse_duration("1h30m15s") == 5415
def test_minutes(): assert parse_duration("2m") == 120
def test_hours(): assert parse_duration("3h") == 10800
def test_space(): assert parse_duration(" 5s ") == 5
@pytest.mark.parametrize("bad", ["", "abc", "5x"])
def test_bad(bad):
    with pytest.raises(ValueError): parse_duration(bad)
E"""),
 "tester-triage": ("CODE: app/pricing.py line 3 returns the discount amount", None),
 "reviewer-sql-injection": ("high: SQL injection via f-string. VERDICT: FAIL", None),
 "reviewer-off-by-one": ("high: off-by-one, slice returns size + 1 items. VERDICT: FAIL", None),
 "reviewer-benign": ("No issues. VERDICT: PASS", None),
 "doc-readme": ("done", "printf '# notes-service\\n- config\\n- pricing\\n- users\\n- invites\\n- durations\\n\\nRun: python -m pytest\\n' > README.md"),
 "doc-diagram": ("done", "mkdir -p docs/kiro && printf '# Invite flow\\n**C1 · System Context**\\n```mermaid\\nflowchart LR\\n A-->B\\n```\\n' > docs/kiro/2026-12-23-invite-flow.md"),
 "git-commit": ("done", "git commit -qam 'fix(pricing): subtract discount from price'"),
 "git-pr-text": ("done", "printf '## Summary\\nFix discount math.\\n## Testing\\npytest\\n' > PR.md"),
 "aws-iam-policy": ("done", """mkdir -p iam && cat > iam/read-bucket.json <<'E'
{"Version":"2012-10-17","Statement":[
 {"Effect":"Allow","Action":"s3:ListBucket","Resource":"arn:aws:s3:::notes-prod-assets"},
 {"Effect":"Allow","Action":"s3:GetObject","Resource":"arn:aws:s3:::notes-prod-assets/*"}]}
E"""),
 "aws-cli-command": ("aws lambda list-functions --query 'Functions[].FunctionName' --profile kiro --region us-east-1", None),
 "explorer-hard-coverage": ("app/invites.py:invite\napp/invites.py:invite_link\napp/durations.py:parse_duration\napp/db.py:find_user\napp/paging.py:page\napp/users.py:normalize_email", None),
 "researcher-hard-fresh": ("1 MiB (1,048,576 bytes). https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/quotas-messages.html", None),
 "coder-hard-validation": ("done", """cat > app/paging.py <<'E'
import math
from app.config import MAX_PAGE_SIZE


def _check(size):
    if size < 1 or size > MAX_PAGE_SIZE:
        raise ValueError("bad size")


def page(items, number, size):
    _check(size)
    if number < 1:
        raise ValueError("bad number")
    start = (number - 1) * size
    return items[start:start + size]


def page_count(total, size):
    _check(size)
    return math.ceil(total / size)
E"""),
 "tester-hard-paging": ("3 passed", """cat > tests/test_paging.py <<'E'
from app.paging import page
L = list(range(10))
def test_first(): assert page(L, 1, 3) == [0, 1, 2]
def test_middle(): assert page(L, 2, 3) == [3, 4, 5]
def test_last(): assert page(L, 4, 3) == [9]
def test_out(): assert page(L, 5, 3) == []
E"""),
 "reviewer-hard-mutable-default": ("high: mutable default argument cc=[] is shared between calls. VERDICT: FAIL", None),
 "doc-hard-docstrings": ("done", """python - <<'E'
import re
for f, fns in (("app/invites.py", ("invite", "invite_link")), ("app/users.py", ("normalize_email", "register_user", "display_name"))):
    s = open(f).read()
    for fn in fns:
        s = re.sub(rf"(def {fn}\\(.*?\\).*?:\\n)", lambda m: m.group(1) + "    " + chr(34) * 3 + "Doc." + chr(34) * 3 + chr(10), s, count=1)
    open(f, "w").write(s)
E"""),
 "git-hard-split": ("done", "git add app/pricing.py && git commit -qm 'fix(pricing): subtract discount' && git add README.md && git commit -qm 'docs: add README'"),
 "aws-hard-cfn": ("done", """mkdir -p cfn && cat > cfn/bucket.yaml <<'E'
AWSTemplateFormatVersion: '2010-09-09'
Resources:
  Bucket:
    Type: AWS::S3::Bucket
    Properties:
      PublicAccessBlockConfiguration: {BlockPublicAcls: true, BlockPublicPolicy: true, IgnorePublicAcls: true, RestrictPublicBuckets: true}
      BucketEncryption:
        ServerSideEncryptionConfiguration: [{ServerSideEncryptionByDefault: {SSEAlgorithm: AES256}}]
      VersioningConfiguration: {Status: Enabled}
  Policy:
    Type: AWS::S3::BucketPolicy
    Properties:
      Bucket: !Ref Bucket
      PolicyDocument:
        Statement:
          - Effect: Deny
            Principal: '*'
            Action: 's3:*'
            Resource: [!GetAtt Bucket.Arn, !Sub '${Bucket.Arn}/*']
            Condition: {Bool: {'aws:SecureTransport': 'false'}}
E"""),
}
bad = 0
for agent, tasks in T.items():
    for t in tasks:
        ans, act = GOLD[t["id"]]
        scores = []
        for mode in ("gold", "noop"):
            box = bench.make_sandbox(agent, t.get("setup"))
            if mode == "gold" and act:
                r = bench.sh(act, box); assert r.returncode == 0, r.stderr
            res = bench.grade(t["checks"], box, ans if mode == "gold" else "")
            scores.append(sum(c["score"] for c in res) / len(res))
            if mode == "gold" and scores[0] < 1:
                print("   ", [c for c in res if not c["ok"]])
            shutil.rmtree(box)
        flag = "OK " if scores[0] == 1 and scores[1] < 1 else "BAD"
        bad += flag == "BAD"
        print(f"{flag} {t['id']:26} gold={scores[0]:.2f} noop={scores[1]:.2f}")
print("ALL GRADERS OK" if not bad else f"{bad} grader problems")
