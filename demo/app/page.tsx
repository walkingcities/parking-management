"use client";
import { useEffect, useState, useRef } from "react";
import {
  Check,
  CheckCircle2,
  CarFront,
  ClipboardCheck,
  MapPin,
  Settings2,
  ShieldCheck,
  House,
  LayoutDashboard,
  Link2,
  RotateCcw,
  Download,
  X,
  Info,
  Clock3,
  Copy,
  Printer,
  Eye,
} from "lucide-react";
import {
  areas,
  initial,
  kinds,
  kindsText,
  names,
  plates,
  options,
  type Room,
  type Config,
  type Action,
} from "./model";

const repo = "https://github.com/walkingcities/parking-management";
const tabs = ["Board", "Resident", "Patrol", "Set up"];
const icons = [LayoutDashboard, House, ShieldCheck, Settings2];
const fmt = (time: number) =>
  new Date(time).toLocaleTimeString("en-US", {
    hour: "numeric",
    minute: "2-digit",
  });
const expiry = (time: number) =>
  new Date(time).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
import { api as localApi, Problem } from "./snapshot";
const snapshots = process.env.SNAPSHOT_DEMO === "1";
async function api(body: Parameters<typeof localApi>[0]): Promise<Room> {
  if (snapshots) return localApi(body);
  const response = await fetch("/api/demo", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(10000),
  });
  const result = (await response.json()) as Room & { error: string };
  if (!response.ok) throw new Problem(result.error, response.status);
  return result;
}
function err(e: unknown) {
  return e instanceof Problem
    ? e.message
    : "Couldn’t open this demo. Refresh and try again.";
}
function getTab() {
  return Math.max(
    0,
    ["board", "resident", "patrol", "setup"].indexOf(
      location.hash.split("/")[1],
    ),
  );
}
export default function App() {
  const [room, setRoom] = useState<Room | null>(null),
    [tab, setTab] = useState(0),
    [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(""),
    [notice, setNotice] = useState(""),
    [live, setLive] = useState(true);
  const [plate, setPlate] = useState("GUEST7"),
    [stay, setStay] = useState(4),
    [zone, setZone] = useState("Courtyard");
  const [result, setResult] = useState(""),
    [config, setConfig] = useState<Config>(initial),
    [step, setStep] = useState(1);
  const [modal, setModal] = useState(""),
    [copy, setCopy] = useState(""),
    [shareTab, setShareTab] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null),
    mounted = useRef(false),
    lock = useRef(false);
  const [minutes, setMinutes] = useState(120);
  function url(id: string, view: number) {
    return (
      location.origin +
      location.pathname +
      "#" +
      id +
      "/" +
      ["board", "resident", "patrol", "setup"][view]
    );
  }
  function navigate(view: number, r = room) {
    if (!r) return;
    setTab(view);
    history.replaceState(null, "", url(r.id, view));
    setResult("");
    setProblem("");
    setNotice("");
    window.scrollTo(0, 0);
  }
  function install(r: Room, view: number) {
    setRoom(r);
    setConfig(r.data.config);
    setZone(r.data.config.zones[0]);
    setStay(Math.min(4, r.data.config.hours));
    setStep(1);
    setPlate("GUEST7");
    setLive(true);
    setMinutes(Math.ceil((r.expires - r.now) / 60000));
    navigate(view, r);
  }
  async function start(c: Config, id = "", view = 0) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setProblem("");
    setNotice("");
    setModal("");
    try {
      const r = await api(id ? { id } : { create: c });
      install(r, view);
      return true;
    } catch (e) {
      setProblem(err(e));
    } finally {
      setBusy(false);
      lock.current = false;
    }
  }
  useEffect(() => {
    if (mounted.current) return;
    mounted.current = true;
    const session = location.hash.slice(1).split("/")[0];
    start(initial, session, getTab());
  }, []);
  useEffect(() => {
    const load = () => location.reload();
    window.addEventListener("hashchange", load);
    return () => window.removeEventListener("hashchange", load);
  }, []);
  useEffect(() => {
    if (!room) return;
    const id = room.id;
    let active = true;
    async function refresh() {
      if (document.hidden || lock.current) return;
      try {
        const r = await api({ id });
        if (active && !lock.current) {
          setRoom((old) =>
            old?.id === id && r.version >= old.version ? r : old,
          );
          setLive(true);
          setMinutes(Math.ceil((r.expires - r.now) / 60000));
        }
      } catch (e) {
        if (active && !lock.current) {
          setLive(false);
          if (e instanceof Problem && e.status === 410) {
            setRoom(null);
            setProblem(err(e));
            setModal("");
          }
        }
      }
    }
    const timer = setInterval(refresh, 6000);
    const offline = () => {
      setLive(false);
      setResult("");
    };
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("offline", offline);
    return () => {
      active = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("offline", offline);
    };
  }, [room?.id]);
  useEffect(() => {
    if (modal) {
      setCopy("");
      dialog.current?.showModal();
    } else dialog.current?.close();
  }, [modal]);
  async function submit(action?: Action, msg = "") {
    if (!room || lock.current) return;
    lock.current = true;
    setBusy(true);
    setProblem("");
    setNotice("");
    try {
      const r = await api(
        action
          ? { id: room.id, version: room.version, action }
          : { id: room.id },
      );
      setRoom(r);
      if (snapshots) history.replaceState(null, "", url(r.id, tab));
      setLive(true);
      setNotice(msg);
      setResult(action ? "" : plate);
      setModal("");
      if (action) window.scrollTo(0, 0);
    } catch (e) {
      setProblem(err(e));
      setResult("");
      setModal("");
      if (!(e instanceof Problem)) setLive(false);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  if (!room)
    return (
      <main className="loading">
        <img width="54" height="54" src="./favicon.svg" alt="Walking Cities" />
        <h1>{problem ? "Open a new session" : "Preparing your demo…"}</h1>
        {problem && (
          <>
            <p role="alert">{problem}</p>
            <button onClick={() => start(initial)}>Start fresh</button>
          </>
        )}
      </main>
    );
  const { data, now } = room,
    { log } = data,
    c = data.config,
    name = names[kinds.indexOf(c.kind)];
  const permits = data.permits.filter((p) => p.until > now),
    mine = permits.filter((p) => p.home === 101),
    open = log.filter((l) => l.incident && !l.done);
  const areasSeen = new Set(log.filter((l) => l.area).map((l) => l.area)),
    checks = log.filter((l) => l.area && l.plate);
  const permit = permits.find((p) => p.plate === result),
    valid = !!permit;
  const share = url(room.id, shareTab);
  const hasRoom = mine.length < c.capacity;
  const canSave = !busy && live;
  const confirmEnd = modal === "end";
  function exportPlan() {
    const file = new Blob(
      [
        JSON.stringify(
          { format: "walkingcities-1", ...options.parse(config) },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(file);
    a.download = "parking-settings.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
  return (
    <>
      <header>
        <div className="wrap bar">
          <button className="brand" onClick={() => navigate(0)}>
            <img src="./favicon.svg" width="40" height="40" alt="" />
            <span>
              Walking Cities<small>Parking</small>
            </span>
          </button>
          <div className="tools">
            <button
              className="flat reset"
              onClick={() => setModal("reset")}
              aria-label="Restart demo"
            >
              <RotateCcw />
              <span>Restart</span>
            </button>
            <button
              className="small"
              onClick={() => {
                setShareTab(tab);
                setModal("share");
              }}
            >
              <Link2 />
              Share demo
            </button>
          </div>
        </div>
        <nav aria-label="Demo views" className="wrap">
          {tabs.map((t, i) => {
            const Icon = icons[i];
            return (
              <button
                key={t}
                aria-current={tab === i ? "page" : undefined}
                onClick={() => navigate(i)}
              >
                <Icon />
                {t}
              </button>
            );
          })}
        </nav>
      </header>
      <main className="wrap">
        <div className="session">
          <span>
            <span className={live ? "pulse" : "pulse down"} />
            {live ? (snapshots ? "Demo" : "Live demo") : "Offline"}{" "}
            <span className="subtle"> · Fictional data</span>
          </span>
          <span>
            <Clock3 />
            {minutes} min left
          </span>
        </div>
        {!live && (
          <div className="error" role="alert">
            Connection lost. Reconnect to check current permits.
          </div>
        )}
        {problem && (
          <div className="error" role="alert">
            {problem}
          </div>
        )}
        {notice && (
          <div role="status" className="success">
            <CheckCircle2 />
            {notice}
          </div>
        )}
        {tab === 0 && (
          <>
            <section className="hero">
              <div>
                <div className="eyebrow">Board overview</div>
                <h1>{name}</h1>
                <p>
                  {c.homes} homes · {c.zones.length} parking area
                  {c.zones.length !== 1 ? "s" : ""}
                </p>
                <div className="actions">
                  <button className="bright" onClick={() => navigate(1)}>
                    Register a guest
                  </button>
                  <button className="glass" onClick={() => navigate(2)}>
                    Check a plate
                  </button>
                </div>
              </div>
              <img src="./courtyard.svg" alt="Illustrated parking courtyard" />
            </section>
            <div className="metrics">
              {[
                [CarFront, permits.length, "Active permits"],
                [ClipboardCheck, checks.length, "Vehicle checks"],
                [
                  MapPin,
                  areasSeen.size + " / " + c.zones.length,
                  "Areas visited",
                ],
                [Eye, open.length, "Open cases"],
              ].map(([Icon, n, label]: any) => (
                <div key={label}>
                  <Icon />
                  <div>
                    <b>{n}</b>
                    <small>{label}</small>
                  </div>
                </div>
              ))}
            </div>
            <div className="columns">
              <section className="card">
                <div className="row">
                  <h2>Patrol coverage</h2>
                  <button className="flat" onClick={() => window.print()}>
                    <Printer />
                    Print
                  </button>
                </div>
                <p>Recorded visits in this sample shift</p>
                {c.zones.map((z) => {
                  const rows = log.filter((l) => l.area === z);
                  return (
                    <div className="row entry" key={z}>
                      <div>
                        <strong>{z}</strong>
                        <small>
                          {rows.length
                            ? rows.length +
                              (rows.length === 1 ? " entry" : " entries") +
                              " · Latest " +
                              fmt(rows[0].at)
                            : "Coverage unknown"}
                        </small>
                      </div>
                      <span className={rows.length ? "badge" : "badge amber"}>
                        {rows.length ? "Visited" : "No record"}
                      </span>
                    </div>
                  );
                })}
                <p className="footnote">
                  {new Set(checks.map((l) => l.plate)).size} distinct vehicles ·{" "}
                  {log.filter((l) => l.area && !l.plate).length} empty area{" "}
                  {log.filter((l) => l.area && !l.plate).length === 1
                    ? "visit"
                    : "visits"}
                </p>
                <p className="footnote">
                  A visit doesn’t prove every stall was checked.
                </p>
              </section>
              <section className="card">
                <h2>Recent activity</h2>
                <p>Sample events across all demo views</p>
                <div
                  className="events"
                  tabIndex={0}
                  role="region"
                  aria-label="Recent activity"
                >
                  {log.map((l) => (
                    <div key={l.id} className="entry row">
                      <div>
                        <strong>
                          {l.label}
                          {l.plate ? " · " + l.plate : ""}
                        </strong>
                        <small>
                          {l.area || "Household activity"}
                          {l.done ? " · Reviewed" : ""}
                        </small>
                      </div>
                      <time>{fmt(l.at)}</time>
                    </div>
                  ))}
                </div>
              </section>
            </div>
            <div className="card review">
              <h2>Manager review</h2>
              <p>
                Practice a manager decision here. In the full app, board viewers
                have read-only reporting access.
              </p>
              {open.map((l) => (
                <div className="row entry" key={l.id}>
                  <strong>
                    {l.plate} · Missing permit · {l.area} · {fmt(l.at)}
                  </strong>
                  <button
                    className="light small"
                    disabled={!canSave}
                    onClick={() =>
                      submit(
                        { kind: "resolve", id: l.id },
                        "Practice review saved. No external action was taken.",
                      )
                    }
                  >
                    Mark reviewed
                  </button>
                </div>
              ))}
              {!open.length && <p className="success">All cases reviewed.</p>}
            </div>
          </>
        )}
        {tab === 1 && (
          <div className="narrow">
            <div className="eyebrow">{name} · Home 101</div>
            <h1>Resident parking</h1>
            <p>
              Register a visitor, then check the same plate in Patrol. No app
              download or resident details needed.
            </p>
            {mine.map((p) => (
              <section key={p.plate} className="card">
                <div className="row">
                  <b className="plate">{p.plate}</b>
                  <span className="badge">Active</span>
                </div>
                <p>CA · Expires {expiry(p.until)}</p>
                <div className="actions">
                  <button
                    onClick={() => {
                      setPlate(p.plate);
                      navigate(2);
                    }}
                  >
                    Try this in Patrol
                  </button>
                  <button
                    className="flat"
                    onClick={() => {
                      setPlate(p.plate);
                      setModal("end");
                    }}
                  >
                    End permit
                  </button>
                </div>
              </section>
            ))}
            {hasRoom ? (
              <form
                className="card stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  submit(
                    { kind: "register", plate: plate as any, hours: stay },
                    plate + " registered for Home 101.",
                  );
                }}
              >
                <h2>New guest permit</h2>
                <label>
                  Fictional California plate
                  <select
                    value={plate}
                    onChange={(e) => setPlate(e.target.value)}
                  >
                    {plates.map((p) => (
                      <option key={p} value={p}>
                        {p}
                        {permits.some((v) => v.plate === p)
                          ? " · Already active"
                          : ""}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Stay in hours
                  <input
                    value={stay || ""}
                    onChange={(e) => setStay(Number(e.target.value))}
                    type="number"
                    required
                    min={1}
                    max={c.hours}
                  />
                </label>
                <small>
                  Up to {c.hours} hours. A permit doesn't reserve a space.
                </small>
                <button disabled={!canSave}>Register guest</button>
              </form>
            ) : (
              <p className="tip">
                Your household is using all available permits ({c.capacity}).
                End a stay before registering another vehicle.
              </p>
            )}
            <button
              className="flat"
              onClick={() => {
                setShareTab(2);
                setModal("share");
              }}
            >
              <Link2 />
              Invite someone to check a plate
            </button>
          </div>
        )}
        {tab === 2 && (
          <div className="narrow">
            <div className="eyebrow">{name} · Patrol</div>
            <h1>Check a plate</h1>
            <p>
              Try SAMPLE2 for a permit or DEMO42 for a prior incident. A search
              alone won’t log a visit.
            </p>
            <form
              className="card stack"
              onSubmit={(e) => {
                e.preventDefault();
                submit();
              }}
            >
              <label>
                Parking area
                <select
                  value={zone}
                  onChange={(e) => {
                    setZone(e.target.value);
                    setResult("");
                  }}
                >
                  {c.zones.map((z) => (
                    <option key={z}>{z}</option>
                  ))}
                </select>
              </label>
              <label>
                Fictional California plate
                <select
                  value={plate}
                  onChange={(e) => {
                    setPlate(e.target.value);
                    setResult("");
                  }}
                >
                  {plates.map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </select>
              </label>
              <button disabled={!canSave}>Look up plate</button>
              {result && live && (
                <section
                  className={valid ? "result" : "result missing"}
                  aria-live="polite"
                >
                  <b className="plate">{result}</b>
                  <h2>{valid ? "Valid permit" : "No active permit"}</h2>
                  <p>
                    {valid
                      ? "Expires " +
                        expiry(permit!.until) +
                        ". Check area rules separately."
                      : "Confirm the plate and location before reporting."}
                  </p>
                  <small>
                    {log.filter((l) => l.incident && l.plate === result).length}{" "}
                    prior incidents in the demo
                  </small>
                  <div className="actions">
                    <button
                      type="button"
                      disabled={!canSave}
                      onClick={() =>
                        submit(
                          {
                            kind: "check",
                            zone: zone as any,
                            plate: result as any,
                            incident: false,
                          },
                          "Check logged. View coverage on the Board tab.",
                        )
                      }
                    >
                      Log check
                    </button>
                    {!valid && (
                      <button
                        type="button"
                        disabled={!canSave}
                        className="light"
                        onClick={() => setModal("case")}
                      >
                        Record a case
                      </button>
                    )}
                  </div>
                </section>
              )}
              <button
                type="button"
                className="flat"
                disabled={!canSave}
                onClick={() =>
                  submit(
                    { kind: "empty", zone: zone as any },
                    "Empty area logged. Check the Board tab.",
                  )
                }
              >
                Log an empty area instead
              </button>
            </form>
            <button className="flat" onClick={() => navigate(0)}>
              View the board report
            </button>
          </div>
        )}
        {tab === 3 && (
          <div className="narrow">
            <div className="eyebrow">Guided setup · Step {step} of 3</div>
            <h1>
              {
                ["Try your property", "Set parking rules", "Review your setup"][
                  step - 1
                ]
              }
            </h1>
            <p>
              Use sample homes only. You can bring these rules into the full app
              later.
            </p>
            <form
              className="card stack"
              onSubmit={async (e) => {
                e.preventDefault();
                if (step < 3) {
                  setStep(step + 1);
                  window.scrollTo(0, 0);
                } else if (options.safeParse(config).success) {
                  if (await start(config))
                    setNotice(
                      "New demo created. Your earlier session stays available at its original link.",
                    );
                }
              }}
            >
              {step === 1 && (
                <>
                  <fieldset>
                    <legend>Property type</legend>
                    <div className="choices">
                      {kinds.map((k, i) => (
                        <label key={k}>
                          <input
                            name="kind"
                            type="radio"
                            checked={config.kind === k}
                            onChange={() =>
                              setConfig({
                                ...config,
                                kind: k,
                                capacity: [1, 2, 2, 1][i],
                                hours: [24, 12, 48, 8][i],
                              })
                            }
                          />
                          {kindsText[i]}
                        </label>
                      ))}
                    </div>
                  </fieldset>
                  <label>
                    How many homes?
                    <input
                      required
                      type="number"
                      min="3"
                      max="2500"
                      value={config.homes || ""}
                      onChange={(e) =>
                        setConfig({ ...config, homes: Number(e.target.value) })
                      }
                    />
                  </label>
                  <small>
                    We’ll use a fictional property name and number the homes
                    starting at 101.
                  </small>
                </>
              )}
              {step === 2 && (
                <>
                  <label>
                    Vehicles per home
                    <input
                      type="number"
                      min="1"
                      max="8"
                      required
                      value={config.capacity || ""}
                      onChange={(e) =>
                        setConfig({
                          ...config,
                          capacity: Number(e.target.value),
                        })
                      }
                    />
                  </label>
                  <label>
                    Guest invitation limit in hours
                    <input
                      type="number"
                      min="1"
                      max="168"
                      required
                      value={config.hours || ""}
                      onChange={(e) =>
                        setConfig({ ...config, hours: Number(e.target.value) })
                      }
                    />
                  </label>
                  <fieldset>
                    <legend>Choose at least one parking area</legend>
                    <div className="choices">
                      {areas.map((z) => (
                        <label key={z}>
                          <input
                            type="checkbox"
                            checked={config.zones.includes(z)}
                            onChange={(e) =>
                              setConfig({
                                ...config,
                                zones: e.target.checked
                                  ? [...config.zones, z]
                                  : config.zones.filter((x) => x !== z),
                              })
                            }
                          />
                          {z}
                        </label>
                      ))}
                    </div>
                  </fieldset>
                </>
              )}
              {step === 3 && (
                <>
                  <h2>{names[kinds.indexOf(config.kind)]}</h2>
                  <p>
                    {config.homes} sample homes · {config.capacity} vehicle
                    {config.capacity === 1 ? "" : "s"} per home · {config.hours}
                    -hour guest limit
                  </p>
                  <p>{config.zones.join(" · ")}</p>
                  <small>
                    Start a separate two-hour session with these settings. Your
                    other sessions stay unchanged.
                  </small>
                </>
              )}
              <div className="row">
                {step > 1 && (
                  <button
                    type="button"
                    className="flat"
                    onClick={() => setStep(step - 1)}
                  >
                    Back
                  </button>
                )}
                <button disabled={busy || (step === 2 && !config.zones.length)}>
                  {step === 3 ? "Start my demo" : "Continue"}
                </button>
              </div>
            </form>
            <details className="card" open={step === 3}>
              <summary>Ready to set up the full app?</summary>
              <p>
                Save these settings, then use the guided hosting form. A manager
                will still need a hosting account and a paid service for a live
                property.
              </p>
              <p>
                When creating a property, choose “Use demo settings” and select
                your file. Review the sample labels and add your own property
                information before launch.
              </p>
              <div className="actions">
                <button
                  className="light small"
                  onClick={exportPlan}
                  disabled={!options.safeParse(config).success}
                >
                  <Download />
                  Save settings
                </button>
                <a
                  href={repo + "/blob/main/docs/hosting.md"}
                  target="_blank"
                  rel="noreferrer"
                >
                  Hosting guide
                </a>
                <a
                  href={"https://render.com/deploy?repo=" + repo}
                  target="_blank"
                  rel="noreferrer"
                >
                  Review paid hosting
                </a>
              </div>
            </details>
          </div>
        )}
        <aside className="note">
          <Info />{" "}
          <span>
            Practice only.{" "}
            {snapshots
              ? "Changes stay in this browser tab unless you share a snapshot."
              : "Views are open to everyone in this session."}{" "}
            Times use your device’s local time. No real permits, notices or tow
            requests are issued.
          </span>
        </aside>
      </main>
      <footer className="wrap row">
        <strong>Walking Cities Parking</strong>
        <a href={repo} target="_blank" rel="noreferrer">
          Open-source project
        </a>
      </footer>
      <dialog ref={dialog} onCancel={() => setModal("")}>
        <div className="row">
          <h2>
            {modal === "share"
              ? snapshots
                ? "Share a copy"
                : "Share this session"
              : modal === "reset"
                ? "Start fresh?"
                : confirmEnd
                  ? "End this permit?"
                  : "Record a practice case?"}
          </h2>
          <button
            className="flat"
            aria-label="Close"
            onClick={() => setModal("")}
          >
            <X />
          </button>
        </div>
        {modal === "share" ? (
          <div className="stack">
            <p>
              {snapshots ? (
                <span>
                  Send a snapshot to let someone try your setup and see the same
                  permits for {minutes} more minutes. Each person works in their
                  own copy. Later changes stay separate.
                </span>
              ) : (
                <span>
                  People with this session link can try all views and see your
                  changes for {minutes} more minutes. Share the main demo link
                  for separate sessions.
                </span>
              )}
            </p>
            <label>
              Open on
              <select
                value={shareTab}
                onChange={(e) => {
                  setShareTab(Number(e.target.value));
                  setCopy("");
                }}
              >
                {tabs.map((t, i) => (
                  <option value={i} key={t}>
                    {t}
                  </option>
                ))}
              </select>
            </label>
            {[
              [snapshots ? "Snapshot link" : "Session link", share],
              ["Main demo link", location.origin + location.pathname],
            ].map(([title, link]) => (
              <div key={title}>
                <label>
                  {title}
                  <input
                    readOnly
                    onFocus={(e) => e.target.select()}
                    value={link}
                  />
                </label>
                <button
                  className="flat"
                  onClick={async () => {
                    try {
                      await navigator.clipboard.writeText(link);
                      setCopy(title);
                    } catch {
                      setCopy("manual");
                    }
                  }}
                >
                  {copy === title ? (
                    <>
                      <Check />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy />
                      Copy {title.toLowerCase()}
                    </>
                  )}
                </button>
              </div>
            ))}
            {copy === "manual" && (
              <small>Select and copy the link above.</small>
            )}
          </div>
        ) : (
          <>
            <p>
              {modal === "reset"
                ? "Start a new sample property. People using the current link can finish their own rehearsal."
                : confirmEnd
                  ? plate + " will no longer have a permit."
                  : "Log a visit and send " +
                    result +
                    " to the demo manager for review. No notice will be sent."}
            </p>
            <div className="actions">
              <button
                onClick={() =>
                  modal === "reset"
                    ? start(initial)
                    : confirmEnd
                      ? submit(
                          { kind: "end", plate: plate as any },
                          "Permit ended.",
                        )
                      : submit(
                          {
                            kind: "check",
                            plate: result as any,
                            zone: zone as any,
                            incident: true,
                          },
                          "Case added to the demo review list.",
                        )
                }
              >
                Confirm
              </button>
              <button className="light" onClick={() => setModal("")}>
                Cancel
              </button>
            </div>
          </>
        )}
      </dialog>
    </>
  );
}
