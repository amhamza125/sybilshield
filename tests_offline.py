"""Offline negative + positive suite for SybilShield v0.5.0 (stubbed GenVM).
Run: python3 tests_offline.py

Mirrors the FlightCover tests-v1.1 harness pattern: WEB maps URL ->
(status, body bytes) (a missing key raises, like an unreachable host),
PROMPT_FN stubs the LLM jury, and the TreeMap stub RAISES on direct
construction so a contract that instantiates a generic storage class in
__init__ dies here, offline, instead of at deploy time. Every negative
test asserts the exact error code, unchanged stored state, and zero fund
movement (the contract is non-payable and its balance stays 0; the only
balance a test ever sees is the GenVM stray from a deliberately
value-bearing rejected call, asserted explicitly where it occurs).
"""
import sys, os, types, json, calendar, datetime as _dt

TRANSFERS = []          # (recipient, amount) emitted via _Recipient.emit_transfer
WEB = {}                # url -> (status, bytes) | bytes; missing key = fetch failure
URLS = []               # every URL requested through the web stub, in order
PROMPT_FN = None        # callable(prompt, images) -> jury verdict stub
CLOCK = {"iso": "2026-11-23T00:00:00"}

class UserError(Exception):
    pass

class GenerationError(Exception):
    """Stub of genlayer.storage._internal.generate.GenerationError."""

class _Msg:
    sender_address = "0x" + "a" * 40
    value = 0
    @property
    def datetime(self):
        return CLOCK["iso"]

class _Resp:
    def __init__(self, body, status=200):
        self.body = body
        self.status = status

class _Web:
    @staticmethod
    def get(url):
        URLS.append(url)
        if url not in WEB:
            raise Exception("unreachable: " + str(url))
        v = WEB[url]
        if isinstance(v, tuple):
            return _Resp(v[1], v[0])
        return _Resp(v, 200)

class _Nondet:
    web = _Web()
    @staticmethod
    def exec_prompt(prompt, response_format=None, images=None):
        assert PROMPT_FN is not None, "no jury stub set"
        return PROMPT_FN(prompt, images)

class _Eq:
    @staticmethod
    def strict_eq(fn):
        return fn()

class _Public:
    def write(self, fn):
        return fn
    write.payable = staticmethod(lambda fn: fn)
    def view(self, fn):
        return fn

class _Recipient:
    def __init__(self, addr):
        self.addr = str(addr)
    def emit_transfer(self, value=None):
        TRANSFERS.append((self.addr, int(value)))

def _contract_interface(cls):
    return _Recipient

class _Contract:
    balance = 0

gl = types.ModuleType("genlayer")
gl.contract = types.SimpleNamespace(Contract=_Contract)
gl.public = _Public()
gl.vm = types.SimpleNamespace(UserError=UserError)
gl.message = _Msg()
gl.nondet = _Nondet()
gl.eq_principle = _Eq()
gl.evm = types.SimpleNamespace(contract_interface=_contract_interface)
storage = types.ModuleType("genlayer.storage")

# GenVM rule enforced by this stub: generic storage classes may only be
# allocated through the class-annotation machinery — never by calling
# TreeMap() directly (e.g. inside a contract's __init__). Direct
# construction raises GenerationError, exactly as the real VM rejects it
# at deploy time. Only fresh()'s allocation step may create instances.
_ALLOCATING = {"on": False}

class TreeMap(dict):
    def __init__(self, *args, **kwargs):
        if not _ALLOCATING["on"]:
            raise GenerationError(
                "generic storage classes can not be instantiated with "
                "__init__, please, use gl.storage.inmem_allocate")
        super().__init__(*args, **kwargs)

def _inmem_allocate(cls, *args, **kwargs):
    _ALLOCATING["on"] = True
    try:
        return cls(*args, **kwargs)
    finally:
        _ALLOCATING["on"] = False

storage.TreeMap = TreeMap
storage.GenerationError = GenerationError
storage.inmem_allocate = _inmem_allocate
gtypes = types.ModuleType("genlayer.types")
gtypes.Address = lambda a: str(a)
gtypes.u256 = int
gtypes.bigint = int
sys.modules["genlayer"] = gl
sys.modules["genlayer.storage"] = storage
sys.modules["genlayer.types"] = gtypes

SRC_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SybilShield.py")
SRC = open(SRC_PATH).read()
ns = {}
exec(compile(SRC, SRC_PATH, "exec"), ns)
SybilShield = ns["SybilShield"]

A = "0xd2af69bb67d446526661a80a280820599c601ed3"   # requester 1
B = "0x0bba411375d7074178980e610b5311dd6ed34d74"   # requester 2 / outsider
S1 = "0x" + "b" * 40                                # subject 1
S2 = "0x" + "c" * 40                                # subject 2
S3 = "0x" + "d" * 40                                # subject 3
ZERO = "0x" + "0" * 40
T0 = calendar.timegm((2026, 11, 23, 0, 0, 0))
DAY = 86400
GH = "https://api.github.com/users/"
EX = "https://scan.bradbury.genlayer.com/api/v1/transactions?address="

def set_time(unix):
    CLOCK["iso"] = _dt.datetime.utcfromtimestamp(unix).strftime("%Y-%m-%dT%H:%M:%S")

def now_unix():
    s = CLOCK["iso"]
    return calendar.timegm((int(s[0:4]), int(s[5:7]), int(s[8:10]),
                            int(s[11:13]), int(s[14:16]), int(s[17:19])))

_MAPS = ("atts", "reqs", "profiles", "ring")
_SCALARS = ("cool", "valid_secs", "req_timeout", "thin_tx", "nchecks")

def fresh(cool=100, valid=1000, timeout=50, thin=5, balance=0, defaults=False):
    gl.message.sender_address = A
    TRANSFERS.clear()
    WEB.clear()
    URLS.clear()
    globals()["PROMPT_FN"] = None
    c = SybilShield.__new__(SybilShield)
    _ALLOCATING["on"] = True
    try:
        for m in _MAPS:
            setattr(c, m, TreeMap())
    finally:
        _ALLOCATING["on"] = False
    if defaults:
        SybilShield.__init__(c)
    else:
        SybilShield.__init__(c, cool, valid, timeout, thin)
    c.balance = balance
    return c

def call(c, sender, fn, *args, value=0):
    """Run one top-level call the way the chain would: value lands first,
    transfers emitted during the call leave the contract balance."""
    gl.message.sender_address = sender
    gl.message.value = value
    if value:
        c.balance += value
    before = len(TRANSFERS)
    try:
        out = fn(*args)
    finally:
        for (_r, amt) in TRANSFERS[before:]:
            c.balance -= amt
    return out

def _snap(c):
    parts = [json.dumps({k: v for k, v in getattr(c, m).items()}, sort_keys=True) for m in _MAPS]
    parts += [str(getattr(c, s)) for s in _SCALARS]
    parts.append(str(len(TRANSFERS)))
    return tuple(parts)

def expect_err(c, sender, fn, *args, code, value=0):
    """Assert the exact error code, unchanged stored state, and zero fund
    movement. (For value-bearing calls the sent value itself stays in the
    balance as the GenVM stray — asserted separately by the caller.)"""
    snap = _snap(c)
    bal = int(c.balance)
    try:
        call(c, sender, fn, *args, value=value)
    except UserError as e:
        assert str(e) == code, f"expected {code}, got {e}"
        assert _snap(c) == snap, f"state changed on {code}"
        assert int(c.balance) == bal + value, f"funds moved on {code}"
        return
    raise AssertionError(f"expected UserError {code}, call succeeded")

def jury(band, reason):
    def fn(prompt, images):
        return {"band": band, "reason_code": reason}
    return fn

def gh_user(created="2011-01-25T18:44:36Z", repos=8, followers=1000, bio=None, subject=None,
            login="octocat", github_id=583231):
    if bio is None:
        bio = "SybilShield:" + (subject or S1)
    return (200, json.dumps({"login": login, "id": github_id,
                             "created_at": created, "public_repos": repos,
                             "followers": followers, "bio": bio}).encode())

def serve_wallet(subject, tx_count, last="2026-11-01T00:00:00Z"):
    # Explorer v1 shape: {total, transactions:[{submission_timestamp}]} —
    # one URL serves both the count and the newest-first list.
    ts = calendar.timegm((int(last[0:4]), int(last[5:7]), int(last[8:10]),
                          int(last[11:13]), int(last[14:16]), int(last[17:19])))
    txs = [{"submission_timestamp": ts}] if tx_count > 0 else []
    WEB[EX + subject + "&page=1&page_size=1"] = (
        200, json.dumps({"total": tx_count, "page": 1, "page_size": 1,
                         "transactions": txs}).encode())

def serve_github(username, subject=None, **kw):
    kw.setdefault("login", username.lower())
    if "github_id" not in kw:
        # Deterministic distinct immutable id per login unless a test
        # explicitly models a rename by passing the same id.
        kw["github_id"] = 100000 + (__import__("zlib").crc32(username.lower().encode()) % 800000000)
    WEB[GH + username.lower()] = gh_user(subject=subject, **kw)

def att(c, subject):
    r = c.get_attestation(subject)
    return json.loads(r) if r else None

PASS = []
FAIL = []

def check(name, fn):
    try:
        fn()
        PASS.append(name)
        print("PASS", name)
    except Exception as e:
        FAIL.append((name, repr(e)))
        print("FAIL", name, "->", repr(e))

# ------------------------------------------------------------------ tests
def t01_happy_path_full_signals():
    set_time(T0)
    c = fresh()
    serve_github("octocat")
    serve_wallet(S1, 120)
    r = call(c, S1, c.request_check, "octocat")
    assert json.loads(r)["github"] == "octocat" and json.loads(r)["github_id"]
    assert json.loads(c.get_request(S1))["requester"] == S1
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["band"] == "HUMAN_LIKELY" and out["clamped"] == 0
    a = att(c, S1)
    assert a["band"] == "HUMAN_LIKELY" and a["reason_code"] == "STRONG_HISTORY"
    assert a["score"] == 90 and a["live"] is True and a["clamped"] == 0
    assert a["checked_at"] == str(T0) and a["expires_at"] == str(T0 + 1000)
    assert a["github_id"] == a["signals"]["github_id"]
    assert a["signals"]["github_age_days"] > 5000 and a["signals"]["wallet_tx_count"] == 120
    assert c.is_eligible(S1) is True
    assert c.get_request(S1) == ""                       # pending consumed
    recent = json.loads(c.list_recent_checks(0, 10))
    assert len(recent) == 1 and recent[0]["subject"] == S1 and recent[0]["band"] == "HUMAN_LIKELY"
    assert json.loads(c.get_config())["checks_total"] == 1
    assert GH + "octocat" in URLS                        # frozen username fetched
    assert int(c.balance) == 0 and TRANSFERS == []

def t02_pending_exists_and_username_immutable():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    expect_err(c, S1, c.request_check, "someoneelse", code="PENDING_EXISTS")
    expect_err(c, S1, c.request_check, "octocat", code="PENDING_EXISTS")
    assert json.loads(c.get_request(S1))["github"] == "octocat"   # unchanged
    serve_github("octocat")
    serve_wallet(S1, 120)
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    call(c, S1, c.run_check, S1)
    assert GH + "octocat" in URLS and GH + "someoneelse" not in URLS
    assert int(c.balance) == 0

def t03_attestation_live():
    set_time(T0)
    c = fresh()
    serve_wallet(S1, 120)
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    call(c, S1, c.run_check, S1)
    set_time(T0 + 10)
    expect_err(c, S1, c.request_check, "octocat", code="ATTESTATION_LIVE")
    expect_err(c, S2, c.request_check, "octocat", code="PROFILE_IN_USE")
    assert int(c.balance) == 0

def t04_cooldown_active():
    set_time(T0)
    c = fresh(cool=1000, valid=100)          # attestation expires before cooldown ends
    serve_wallet(S1, 120)
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("UNCERTAIN", "MIXED_SIGNALS")
    call(c, S1, c.run_check, S1)
    set_time(T0 + 101)                        # expired, but 101 < 1000 cooldown
    assert c.is_eligible(S1) is False
    expect_err(c, S1, c.request_check, "octocat", code="COOLDOWN_ACTIVE")
    set_time(T0 + 1001)                       # cooldown over
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    assert json.loads(c.get_request(S1))["requested_at"] == str(T0 + 1001)
    assert int(c.balance) == 0

def t05_run_check_no_pending():
    set_time(T0)
    c = fresh()
    expect_err(c, S1, c.run_check, S1, code="NO_REQUEST_TO_RUN")
    expect_err(c, B, c.run_check, S2, code="ONLY_SUBJECT")
    assert int(c.balance) == 0

def t06_clear_pending_exit():
    set_time(T0)
    c = fresh()
    expect_err(c, A, c.clear_pending, S1, code="NO_PENDING_REQUEST")
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    set_time(T0 + 49)
    expect_err(c, B, c.clear_pending, S1, code="PENDING_NOT_EXPIRED")
    assert json.loads(c.get_request(S1))["github"] == "octocat"   # still there
    set_time(T0 + 50)
    r = call(c, B, c.clear_pending, S1)        # anyone may clear
    assert r == "PENDING_CLEARED"
    assert c.get_request(S1) == ""
    # A cleared request starts NO cooldown: a fresh request is accepted
    # immediately, even though no check ever completed.
    call(c, S1, c.request_check, "octocat")
    assert json.loads(c.get_request(S1))["requested_at"] == str(T0 + 50)
    assert int(c.balance) == 0

def t07_bad_subject():
    set_time(T0)
    c = fresh()
    for bad in ("0x123", "not-an-address", ZERO, "0x" + "g" * 40, "0x" + "b" * 41, ""):
        expect_err(c, S1, c.run_check, bad, code="BAD_SUBJECT")
        expect_err(c, A, c.clear_pending, bad, code="BAD_SUBJECT")
    # Checksummed sender spelling is stored lowercase; subject-only run
    # accepts the same wallet in either spelling.
    serve_github("octocat", subject=S1)
    serve_wallet(S1, 120)
    call(c, "0x" + "B" * 40, c.request_check, "OctoCat")
    assert json.loads(c.get_request(S1))["subject"] == S1
    assert json.loads(c.get_request(S1))["github"] == "octocat"
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    call(c, S1, c.run_check, "0x" + "B" * 40)
    assert c.is_eligible(S1) is True
    assert int(c.balance) == 0

def t08_bad_username():
    set_time(T0)
    c = fresh()
    for bad in ("", "a" * 40, "bad name", "bad_name", "user!", "a/b", "üser",
                "-", "-abc", "abc-", "a--b"):
        expect_err(c, S1, c.request_check, bad, code="BAD_USERNAME")
    serve_github("a" * 39, subject=S1)
    call(c, S1, c.request_check, "a" * 39)          # boundary: 39 ok
    serve_github("hubot", subject=S2)
    call(c, S2, c.request_check, "hubot")
    assert int(c.balance) == 0

def t09_wallet_fetch_failure_caps_band():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1)
    serve_github("octocat", subject=S1)                # wallet fetch fails
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["band"] == "UNCERTAIN" and out["clamped"] == 1
    a = att(c, S1)
    assert a["band"] == "UNCERTAIN" and a["score"] == 58
    assert a["signals"]["wallet_present"] == 0
    assert c.is_eligible(S1) is False
    assert int(c.balance) == 0

def t10_thin_wallet_caps_band():
    set_time(T0)
    c = fresh()
    serve_wallet(S1, 2)                                # 2 < thin threshold 5
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["band"] == "UNCERTAIN" and out["clamped"] == 1
    assert c.is_eligible(S1) is False
    assert int(c.balance) == 0

def t11_wallet_absent_caps_band():
    set_time(T0)
    c = fresh()
    serve_github("octocat")                            # wallet fetches fail
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["band"] == "UNCERTAIN" and out["clamped"] == 1
    assert c.is_eligible(S1) is False
    assert int(c.balance) == 0

def t12_strong_signals_no_clamp():
    set_time(T0)
    c = fresh()
    serve_wallet(S1, 120)                              # proven GitHub, deep wallet
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["band"] == "HUMAN_LIKELY" and out["clamped"] == 0
    assert c.is_eligible(S1) is True
    assert int(c.balance) == 0

def t13_expired_attestation():
    set_time(T0)
    c = fresh()
    serve_wallet(S1, 120)
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    call(c, S1, c.run_check, S1)
    assert c.is_eligible(S1) is True
    set_time(T0 + 1001)                                # past validity (1000)
    a = att(c, S1)
    assert a is not None and a["live"] is False        # record remains readable
    assert c.is_eligible(S1) is False
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")                # new request accepted
    assert json.loads(c.get_request(S1))["requested_at"] == str(T0 + 1001)
    assert int(c.balance) == 0

def t14_nonpayable_rejection():
    set_time(T0)
    c = fresh()
    expect_err(c, S1, c.request_check, "octocat", code="BAD_AMOUNT", value=5)
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    expect_err(c, S1, c.run_check, S1, code="BAD_AMOUNT", value=5)
    expect_err(c, S1, c.cancel_request, code="BAD_AMOUNT", value=5)
    expect_err(c, S1, c.update_request_username, "hubot", code="BAD_AMOUNT", value=5)
    expect_err(c, A, c.clear_pending, S1, code="BAD_AMOUNT", value=5)
    assert int(c.balance) == 25                        # five GenVM strays, nothing else
    assert TRANSFERS == []

def t15_jury_malformed():
    set_time(T0)
    c = fresh()
    serve_wallet(S1, 120)
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    for bad in ({"band": "MAYBE", "reason_code": "STRONG_HISTORY"},
                {"band": "HUMAN_LIKELY", "reason_code": "WHATEVER"},
                {"band": "HUMAN_LIKELY", "reason_code": "STRONG_HISTORY", "score": 90},
                {"band": "HUMAN_LIKELY"},
                "not a dict"):
        globals()["PROMPT_FN"] = (lambda b: (lambda p, i: b))(bad)
        expect_err(c, S1, c.run_check, S1, code="JURY_MALFORMED")
    assert json.loads(c.get_request(S1))["subject"] == S1   # pending intact
    assert att(c, S1) is None
    globals()["PROMPT_FN"] = jury("UNCERTAIN", "MIXED_SIGNALS")
    call(c, S1, c.run_check, S1)                        # still runnable after failures
    assert att(c, S1)["band"] == "UNCERTAIN"
    assert int(c.balance) == 0

def t16_fetch_failure_is_not_proven():
    set_time(T0)
    c = fresh()
    WEB[GH + "ghost"] = (404, b"{}")                   # GitHub user does not exist
    serve_wallet(S1, 120)
    expect_err(c, S1, c.request_check, "ghost", code="PROFILE_NOT_PROVEN")
    assert c.get_request(S1) == ""
    assert c.get_profile_reservation("ghost") == ""
    serve_github("ghost", subject=S1)                  # bio proof added
    call(c, S1, c.request_check, "ghost")
    globals()["PROMPT_FN"] = jury("UNCERTAIN", "MIXED_SIGNALS")
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["signals"]["github_present"] == 1
    assert out["signals"]["github_proof"] == 1
    assert out["signals"]["wallet_tx_count"] == 120
    assert int(c.balance) == 0

def t17_ring_buffer_bounded():
    set_time(T0)
    c = fresh()
    globals()["PROMPT_FN"] = jury("SYBIL_LIKELY", "NO_PUBLIC_SIGNALS")
    subjects = ["0x%040x" % i for i in range(1, 206)]
    for i, s in enumerate(subjects, 1):
        username = "user%d" % i
        serve_github(username, subject=s)
        call(c, s, c.request_check, username)
        call(c, s, c.run_check, s)
    assert int(c.nchecks) == 205
    assert len(c.ring) == 200                          # storage cannot grow past the ring
    recent = json.loads(c.list_recent_checks(0, 3))
    assert [r["subject"] for r in recent] == [subjects[204], subjects[203], subjects[202]]
    oldest = json.loads(c.list_recent_checks(199, 1))
    assert oldest[0]["subject"] == subjects[5]         # checks 1..5 were overwritten
    assert json.loads(c.list_recent_checks(200, 5)) == []
    assert json.loads(c.get_config())["checks_total"] == 205
    assert int(c.balance) == 0

def t18_default_config_is_production():
    set_time(T0)
    c = fresh(defaults=True)
    cfg = json.loads(c.get_config())
    assert cfg["cooldown_secs"] == 7 * DAY
    assert cfg["validity_secs"] == 90 * DAY
    assert cfg["request_timeout_secs"] == 7 * DAY
    assert cfg["thin_tx_threshold"] == 5
    assert cfg["ring_size"] == 200
    assert int(c.balance) == 0

def t19_bad_config():
    set_time(T0)
    for kw in ({"cooldown_secs": 0}, {"validity_secs": 0}, {"request_timeout_secs": -1},
               {"cooldown_secs": 31536001}, {"validity_secs": 157680001},
               {"request_timeout_secs": 31536001}, {"thin_tx_threshold": 1000001},
               {"thin_tx_threshold": -1}):
        try:
            c = SybilShield.__new__(SybilShield)
            _ALLOCATING["on"] = True
            try:
                for m in _MAPS:
                    setattr(c, m, TreeMap())
            finally:
                _ALLOCATING["on"] = False
            args = {"cooldown_secs": 100, "validity_secs": 1000,
                    "request_timeout_secs": 50, "thin_tx_threshold": 5}
            args.update(kw)
            SybilShield.__init__(c, **args)
            raise AssertionError("constructor accepted " + str(kw))
        except UserError as e:
            assert str(e) == "BAD_CONFIG"

def t20_views_on_unknown_subject():
    set_time(T0)
    c = fresh()
    assert c.get_attestation(S3) == ""
    assert c.get_request(S3) == ""
    assert c.is_eligible(S3) is False
    assert json.loads(c.list_recent_checks(0, 10)) == []
    assert int(c.balance) == 0

def t21_third_party_cannot_lock_out_victim():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1)
    serve_wallet(S1, 120)
    expect_err(c, B, c.request_check, "octocat", code="PROFILE_NOT_PROVEN")
    assert c.get_profile_reservation("octocat") == ""
    call(c, S1, c.request_check, "octocat")
    # An unrelated caller cannot reserve the victim's profile, finalize the
    # victim's request, cancel it, or change its username.
    expect_err(c, B, c.request_check, "OctoCat", code="PROFILE_IN_USE")
    expect_err(c, B, c.run_check, S1, code="ONLY_SUBJECT")
    expect_err(c, B, c.cancel_request, code="NO_PENDING_REQUEST")
    expect_err(c, B, c.update_request_username, "hubot", code="NO_PENDING_REQUEST")
    assert json.loads(c.get_request(S1))["github"] == "octocat"
    assert json.loads(c.get_profile_reservation("OCTOCAT"))["subject"] == S1
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    call(c, S1, c.run_check, S1)
    assert c.is_eligible(S1) is True
    assert int(c.balance) == 0 and TRANSFERS == []

def t22_profile_reuse_pending_live_and_expired():
    set_time(T0)
    c = fresh(cool=100, valid=1000, timeout=50)
    serve_github("octocat", subject=S1)
    serve_wallet(S1, 120)
    call(c, S1, c.request_check, "octocat")
    expect_err(c, S2, c.request_check, "OCTOCAT", code="PROFILE_IN_USE")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    call(c, S1, c.run_check, S1)
    expect_err(c, S2, c.request_check, "octocat", code="PROFILE_IN_USE")
    set_time(T0 + 1001)  # attestation expired and cooldown over
    # The second wallet still cannot prove ownership with S1's bio token,
    # and the rejected attempt does not reserve or lock the profile.
    expect_err(c, S2, c.request_check, "octocat", code="PROFILE_NOT_PROVEN")
    assert att(c, S2) is None
    assert c.get_request(S2) == ""
    call(c, S1, c.request_check, "octocat")
    assert int(c.balance) == 0

def t23_missing_or_wrong_bio_proof_rejected():
    set_time(T0)
    c = fresh()
    serve_wallet(S1, 120)
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    for bio in ("", "SybilShield:" + S2, "SybilShield:" + S1 + "f",
                "sybilshield:" + S1, "SybilShield:" + S1.upper()):
        serve_github("octocat", bio=bio)
        expect_err(c, S1, c.run_check, S1, code="PROFILE_NOT_PROVEN")
        assert att(c, S1) is None
        assert json.loads(c.get_request(S1))["github"] == "octocat"
    serve_github("octocat", bio="Builder. SybilShield:" + S1 + " verified")
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["signals"]["github_proof"] == 1
    assert c.is_eligible(S1) is True
    assert int(c.balance) == 0

def t24_cancel_and_update_release_reservations():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1)
    serve_github("hubot", subject=S2)
    serve_github("monalisa", subject=S1)
    call(c, S1, c.request_check, "octocat")
    call(c, S2, c.request_check, "hubot")
    expect_err(c, S1, c.update_request_username, "HUBOT", code="PROFILE_IN_USE")
    assert json.loads(c.get_request(S1))["github"] == "octocat"
    r = call(c, S1, c.update_request_username, "monalisa")
    assert json.loads(r)["github"] == "monalisa"
    assert json.loads(r)["requested_at"] == str(T0)  # correction keeps expiry bound
    assert c.get_profile_reservation("octocat") == ""
    serve_github("octocat", subject=S3)
    call(c, S3, c.request_check, "octocat")          # released profile reusable
    expect_err(c, B, c.cancel_request, code="NO_PENDING_REQUEST")
    assert json.loads(c.get_request(S1))["github"] == "monalisa"
    assert call(c, S1, c.cancel_request) == "REQUEST_CANCELLED"
    assert c.get_request(S1) == ""
    assert c.get_profile_reservation("monalisa") == ""
    call(c, S1, c.request_check, "monalisa")         # cancel starts no cooldown
    assert int(c.balance) == 0

def t25_expired_clear_releases_reservation():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1)
    call(c, S1, c.request_check, "octocat")
    expect_err(c, S2, c.request_check, "octocat", code="PROFILE_IN_USE")
    set_time(T0 + 49)
    expect_err(c, B, c.clear_pending, S1, code="PENDING_NOT_EXPIRED")
    expect_err(c, S2, c.request_check, "octocat", code="PROFILE_IN_USE")
    set_time(T0 + 50)
    assert call(c, B, c.clear_pending, S1) == "PENDING_CLEARED"
    assert c.get_profile_reservation("octocat") == ""
    serve_github("octocat", subject=S2)
    call(c, S2, c.request_check, "octocat")
    assert json.loads(c.get_profile_reservation("octocat"))["subject"] == S2
    assert int(c.balance) == 0


def t26_renamed_handle_same_github_id_cannot_back_second_wallet():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1, github_id=583231)
    serve_wallet(S1, 120)
    call(c, S1, c.request_check, "octocat")
    # Same immutable account under a renamed handle, bio token now naming
    # the second wallet: pending reservation still blocks by numeric id.
    serve_github("octocat-renamed", subject=S2, github_id=583231)
    expect_err(c, S2, c.request_check, "octocat-renamed", code="PROFILE_IN_USE")
    assert c.get_request(S2) == ""
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    call(c, S1, c.run_check, S1)
    assert att(c, S1)["github_id"] == "583231"
    # Live attestation also blocks the renamed handle for another wallet.
    expect_err(c, S2, c.request_check, "octocat-renamed", code="PROFILE_IN_USE")
    assert att(c, S2) is None
    assert int(c.balance) == 0

def t27_expired_attestation_lazy_eviction_and_abandoned_pending_clear():
    set_time(T0)
    c = fresh(cool=100, valid=1000, timeout=50)
    serve_github("octocat", subject=S1, github_id=583231)
    serve_wallet(S1, 120)
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    call(c, S1, c.run_check, S1)
    set_time(T0 + 1001)  # attestation expired, cooldown over
    # Proven new wallet (bio token updated) lazily evicts/overwrites the
    # expired reservation under both login and numeric id.
    serve_github("octocat", subject=S2, github_id=583231)
    call(c, S2, c.request_check, "octocat")
    res = json.loads(c.get_profile_reservation("octocat"))
    assert res["subject"] == S2 and res["github_id"] == "583231"
    assert json.loads(c.profiles["id:583231"])["subject"] == S2
    # Abandoned pending: permissionless clear after timeout releases both.
    set_time(T0 + 1050)
    expect_err(c, B, c.clear_pending, S2, code="PENDING_NOT_EXPIRED")
    set_time(T0 + 1051)
    assert call(c, B, c.clear_pending, S2) == "PENDING_CLEARED"
    assert c.get_profile_reservation("octocat") == ""
    assert c.profiles["id:583231"] == ""
    assert int(c.balance) == 0

def t28_update_username_atomic_failure_and_success():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1, github_id=111)
    serve_github("hubot", subject=S2, github_id=222)
    serve_github("monalisa", subject=S1, github_id=333)
    call(c, S1, c.request_check, "octocat")
    call(c, S2, c.request_check, "hubot")
    # Failed updates (in-use, then unproven) leave old request/reservation intact.
    expect_err(c, S1, c.update_request_username, "hubot", code="PROFILE_IN_USE")
    serve_github("ghost", subject=S2, github_id=444)
    expect_err(c, S1, c.update_request_username, "ghost", code="PROFILE_NOT_PROVEN")
    req = json.loads(c.get_request(S1))
    assert req["github"] == "octocat" and req["github_id"] == "111"
    assert json.loads(c.get_profile_reservation("octocat"))["subject"] == S1
    assert json.loads(c.profiles["id:111"])["subject"] == S1
    # Successful update reserves new login/id, then releases old login/id.
    r = json.loads(call(c, S1, c.update_request_username, "monalisa"))
    assert r["github"] == "monalisa" and r["github_id"] == "333"
    assert r["requested_at"] == str(T0)
    assert c.get_profile_reservation("octocat") == "" and c.profiles["id:111"] == ""
    assert json.loads(c.get_profile_reservation("monalisa"))["github_id"] == "333"
    assert json.loads(c.profiles["id:333"])["subject"] == S1
    # Released old account can be proven and reserved by another wallet.
    serve_github("octocat", subject=S3, github_id=111)
    call(c, S3, c.request_check, "octocat")
    assert int(c.balance) == 0


def t29_numeric_username_cannot_collide_with_github_id():
    set_time(T0)
    c = fresh()
    serve_github("12345", subject=S1, github_id=999)
    serve_github("alice", subject=S2, github_id=12345)
    call(c, S1, c.request_check, "12345")
    call(c, S2, c.request_check, "alice")   # id 12345 != username "12345"
    assert json.loads(c.get_profile_reservation("12345"))["subject"] == S1
    assert json.loads(c.get_profile_reservation("alice"))["subject"] == S2
    assert json.loads(c.profiles["id:12345"])["subject"] == S2
    assert c.get_profile_reservation("bad name") == ""
    assert int(c.balance) == 0

def t30_update_to_renamed_handle_same_id_keeps_id_reservation():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1, github_id=111)
    serve_github("octocat-renamed", subject=S1, github_id=111)
    call(c, S1, c.request_check, "octocat")
    r = json.loads(call(c, S1, c.update_request_username, "octocat-renamed"))
    assert r["github"] == "octocat-renamed" and r["github_id"] == "111"
    assert c.get_profile_reservation("octocat") == ""
    assert json.loads(c.profiles["id:111"])["github"] == "octocat-renamed"
    # Same account under its new handle still cannot back a second wallet.
    serve_github("octocat-renamed", subject=S2, github_id=111)
    expect_err(c, S2, c.request_check, "octocat-renamed", code="PROFILE_IN_USE")
    assert int(c.balance) == 0

def t31_expired_pending_cannot_run_or_update_and_is_evictable():
    set_time(T0)
    c = fresh()  # timeout 50
    serve_github("octocat", subject=S1, github_id=111)
    call(c, S1, c.request_check, "octocat")
    set_time(T0 + 50)
    serve_wallet(S1, 120)
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    expect_err(c, S1, c.run_check, S1, code="REQUEST_EXPIRED")
    expect_err(c, S1, c.update_request_username, "octocat", code="REQUEST_EXPIRED")
    assert att(c, S1) is None
    # A proven second wallet lazily evicts the expired reservation without
    # waiting for a clear_pending transaction.
    serve_github("octocat", subject=S2, github_id=111)
    call(c, S2, c.request_check, "octocat")
    assert json.loads(c.get_profile_reservation("octocat"))["subject"] == S2
    # The stale owner's cancel must not release the new reservation.
    assert call(c, S1, c.cancel_request) == "REQUEST_CANCELLED"
    assert json.loads(c.get_profile_reservation("octocat"))["subject"] == S2
    assert json.loads(c.get_request(S2))["github"] == "octocat"
    assert int(c.balance) == 0

def t32_owner_can_replace_own_expired_pending():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1, github_id=111)
    serve_github("hubot", subject=S1, github_id=222)
    call(c, S1, c.request_check, "octocat")
    set_time(T0 + 51)
    # Failed replacement (unproven) leaves the expired record untouched.
    serve_github("ghost", subject=S2, github_id=333)
    expect_err(c, S1, c.request_check, "ghost", code="PROFILE_NOT_PROVEN")
    assert json.loads(c.get_request(S1))["github"] == "octocat"
    r = json.loads(call(c, S1, c.request_check, "hubot"))
    assert r["github"] == "hubot" and r["requested_at"] == str(T0 + 51)
    assert c.get_profile_reservation("octocat") == ""
    assert json.loads(c.get_profile_reservation("hubot"))["live"] is True
    # Replacing an expired pending with the SAME login+id refreshes the
    # reservation instead of releasing the one just written.
    set_time(T0 + 102)
    r = json.loads(call(c, S1, c.request_check, "hubot"))
    assert r["requested_at"] == str(T0 + 102)
    res = json.loads(c.get_profile_reservation("hubot"))
    assert res["subject"] == S1 and res["live"] is True
    assert json.loads(c.profiles["id:222"])["subject"] == S1
    assert int(c.balance) == 0

def t33_cooldown_cannot_be_bypassed_by_wallet_rotation():
    set_time(T0)
    c = fresh(cool=1000, valid=100, timeout=50)
    serve_github("octocat", subject=S1, github_id=111)
    serve_wallet(S1, 120)
    call(c, S1, c.request_check, "octocat")
    globals()["PROMPT_FN"] = jury("UNCERTAIN", "MIXED_SIGNALS")
    call(c, S1, c.run_check, S1)
    set_time(T0 + 101)  # attestation expired, cooldown still running
    res = json.loads(c.get_profile_reservation("octocat"))
    assert res["live"] is True and res["expires_at"] == str(T0 + 1000)
    serve_github("octocat", subject=S2, github_id=111)  # bio moved to S2
    expect_err(c, S2, c.request_check, "octocat", code="PROFILE_IN_USE")
    set_time(T0 + 1001)  # cooldown over: identity may move
    assert json.loads(c.get_profile_reservation("octocat"))["live"] is False
    call(c, S2, c.request_check, "octocat")
    assert json.loads(c.get_profile_reservation("octocat"))["subject"] == S2
    assert int(c.balance) == 0

def t34_score_band_consistency_clamp():
    cases = [("HUMAN_LIKELY", "NO_PUBLIC_SIGNALS", "UNCERTAIN", 30, False),
             ("HUMAN_LIKELY", "NEW_ACCOUNTS", "UNCERTAIN", 40, False),
             ("HUMAN_LIKELY", "THIN_ACTIVITY", "UNCERTAIN", 45, False),
             ("SYBIL_LIKELY", "STRONG_HISTORY", "UNCERTAIN", 58, False),
             ("HUMAN_LIKELY", "MIXED_SIGNALS", "HUMAN_LIKELY", 78, True),
             ("SYBIL_LIKELY", "NO_PUBLIC_SIGNALS", "SYBIL_LIKELY", 10, False)]
    for band, reason, want_band, want_score, want_elig in cases:
        set_time(T0)
        c = fresh()
        serve_github("octocat", subject=S1)
        serve_wallet(S1, 120)
        call(c, S1, c.request_check, "octocat")
        globals()["PROMPT_FN"] = jury(band, reason)
        out = json.loads(call(c, S1, c.run_check, S1))
        assert out["band"] == want_band, (band, reason, out)
        assert out["clamped"] == (0 if want_band == band else 1)
        assert att(c, S1)["score"] == want_score
        assert c.is_eligible(S1) is want_elig
    # Brand-new GitHub account caps HUMAN_LIKELY even on STRONG_HISTORY.
    set_time(T0)
    c = fresh()
    serve_github("newbie", subject=S1, created="2026-11-20T00:00:00Z")
    serve_wallet(S1, 120)
    call(c, S1, c.request_check, "newbie")
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["band"] == "UNCERTAIN" and out["clamped"] == 1
    assert c.is_eligible(S1) is False

def t35_fetch_payload_types_and_caps():
    set_time(T0)
    c = fresh()
    # bool id / float counters / future creation are not usable signals.
    WEB[GH + "octocat"] = (200, json.dumps(
        {"login": "octocat", "id": True, "created_at": "2011-01-25T18:44:36Z",
         "public_repos": 8, "followers": 1, "bio": "SybilShield:" + S1}).encode())
    expect_err(c, S1, c.request_check, "octocat", code="PROFILE_NOT_PROVEN")
    # Impossible creation date: proof passes, signal snapshot rejects it at
    # run time and the pending request stays retryable/cancellable.
    WEB[GH + "octocat"] = (200, json.dumps(
        {"login": "octocat", "id": 111, "created_at": "2011-02-31T00:00:00Z",
         "public_repos": 8, "followers": 1, "bio": "SybilShield:" + S1}).encode())
    call(c, S1, c.request_check, "octocat")
    serve_wallet(S1, 120)
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    expect_err(c, S1, c.run_check, S1, code="PROFILE_NOT_PROVEN")
    assert call(c, S1, c.cancel_request) == "REQUEST_CANCELLED"
    serve_github("octocat", subject=S1, github_id=111, repos=8, followers=10**30)
    call(c, S1, c.request_check, "octocat")
    # Float repo count at run time -> profile signal unusable -> retryable.
    WEB[GH + "octocat"] = (200, json.dumps(
        {"login": "octocat", "id": 111, "created_at": "2011-01-25T18:44:36Z",
         "public_repos": 8.5, "followers": 1, "bio": "SybilShield:" + S1}).encode())
    serve_wallet(S1, 10**30)
    globals()["PROMPT_FN"] = jury("HUMAN_LIKELY", "STRONG_HISTORY")
    expect_err(c, S1, c.run_check, S1, code="PROFILE_NOT_PROVEN")
    assert json.loads(c.get_request(S1))["github"] == "octocat"  # intact
    # Huge counters are capped in prompt/storage, never truncated into it raw.
    serve_github("octocat", subject=S1, github_id=111, repos=10**30, followers=10**30)
    seen = {}
    def cap_jury(prompt, images):
        seen["prompt"] = prompt
        return {"band": "HUMAN_LIKELY", "reason_code": "STRONG_HISTORY"}
    globals()["PROMPT_FN"] = cap_jury
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["signals"]["github_public_repos"] == 1000000000
    assert out["signals"]["github_followers"] == 1000000000
    assert out["signals"]["wallet_tx_count"] == 1000000000
    assert "1000000000000000000000000000000" not in seen["prompt"]
    assert int(c.balance) == 0

def t36_pagination_edges():
    set_time(T0)
    c = fresh()
    globals()["PROMPT_FN"] = jury("UNCERTAIN", "MIXED_SIGNALS")
    subjects = ["0x%040x" % i for i in (11, 22, 33)]
    for i, s in enumerate(subjects):
        serve_github("pager%d" % i, subject=s)
        serve_wallet(s, 120)
        call(c, s, c.request_check, "pager%d" % i)
        call(c, s, c.run_check, s)
    assert [r["subject"] for r in json.loads(c.list_recent_checks(0, 2))] == [subjects[2], subjects[1]]
    assert [r["subject"] for r in json.loads(c.list_recent_checks(-5, 2))] == [subjects[2], subjects[1]]
    assert json.loads(c.list_recent_checks(0, 0)) == []
    assert json.loads(c.list_recent_checks(0, -3)) == []
    assert len(json.loads(c.list_recent_checks(0, 9999))) == 3   # capped at 50
    assert json.loads(c.list_recent_checks(9999, 10)) == []
    assert [r["subject"] for r in json.loads(c.list_recent_checks(2, 10))] == [subjects[0]]

def t37_jury_raw_bounds_and_recovery():
    set_time(T0)
    c = fresh()
    serve_github("octocat", subject=S1)
    serve_wallet(S1, 120)
    call(c, S1, c.request_check, "octocat")
    for bad in ("x" * 5000, {"band": 123, "reason_code": "STRONG_HISTORY"},
                ["HUMAN_LIKELY", "STRONG_HISTORY"], None):
        globals()["PROMPT_FN"] = (lambda b: (lambda p, i: b))(bad)
        expect_err(c, S1, c.run_check, S1, code="JURY_MALFORMED")
    assert json.loads(c.get_request(S1))["github"] == "octocat"  # retryable
    globals()["PROMPT_FN"] = lambda p, i: '{"band":"human_likely","reason_code":"strong_history"}'
    out = json.loads(call(c, S1, c.run_check, S1))
    assert out["band"] == "HUMAN_LIKELY" and c.is_eligible(S1) is True
    assert int(c.balance) == 0


TESTS = [t01_happy_path_full_signals, t02_pending_exists_and_username_immutable,
         t03_attestation_live, t04_cooldown_active, t05_run_check_no_pending,
         t06_clear_pending_exit, t07_bad_subject, t08_bad_username,
         t09_wallet_fetch_failure_caps_band, t10_thin_wallet_caps_band,
         t11_wallet_absent_caps_band, t12_strong_signals_no_clamp,
         t13_expired_attestation, t14_nonpayable_rejection, t15_jury_malformed,
         t16_fetch_failure_is_not_proven, t17_ring_buffer_bounded,
         t18_default_config_is_production, t19_bad_config, t20_views_on_unknown_subject,
         t21_third_party_cannot_lock_out_victim,
         t22_profile_reuse_pending_live_and_expired,
         t23_missing_or_wrong_bio_proof_rejected,
         t24_cancel_and_update_release_reservations,
         t25_expired_clear_releases_reservation,
         t26_renamed_handle_same_github_id_cannot_back_second_wallet,
         t27_expired_attestation_lazy_eviction_and_abandoned_pending_clear,
         t28_update_username_atomic_failure_and_success,
         t29_numeric_username_cannot_collide_with_github_id,
         t30_update_to_renamed_handle_same_id_keeps_id_reservation,
         t31_expired_pending_cannot_run_or_update_and_is_evictable,
         t32_owner_can_replace_own_expired_pending,
         t33_cooldown_cannot_be_bypassed_by_wallet_rotation,
         t34_score_band_consistency_clamp,
         t35_fetch_payload_types_and_caps,
         t36_pagination_edges,
         t37_jury_raw_bounds_and_recovery]

if __name__ == "__main__":
    for t in TESTS:
        check(t.__name__, t)
    print()
    print(f"{len(PASS)}/{len(TESTS)} passed")
    if FAIL:
        print("FAILURES:")
        for name, err in FAIL:
            print(" ", name, "->", err)
        sys.exit(1)
