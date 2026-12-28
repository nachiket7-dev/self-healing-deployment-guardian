import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ReleasePicture } from "@/components/release/ReleasePicture";
import { Thread } from "@/components/release/Thread";
import { Announcer } from "@/lib/announce";
import { RECORDED, loadRecorded, momentOf, secondsOf, type Recording } from "@/lib/recording";
import badFile from "@/lib/recordings/1.0-1.2.json";
import goodFile from "@/lib/recordings/1.0-1.1.json";
import { clock, describeCheck, describeRelease, isGoing, type Release, type Room } from "@/lib/release";
import { QUIET_LIMIT_MS, WAKE_LIMIT_MS } from "@/lib/room";
import { compare } from "@/lib/truth";
import { ReleasePage } from "@/pages/ReleasePage";

const [bad, good] = [badFile, goodFile] as unknown as Recording[];
/** Every moment of a recorded release, as the page got it. */
const moments = (recording: Recording) => recording.frames.map((f) => momentOf(recording, f.at_s, 1));
const BAD = moments(bad);
const GOOD = moments(good);
const last = BAD.at(-1)!;
const at = (phase: string) => BAD.map((r) => r.phase).lastIndexOf(phase as Release["phase"]);

describe("the sentence at the top", () => {
  it("never says that the old version is well before that was checked", () => {
    for (const r of BAD) {
      const checked = r.windows.some((w) => w.state === "resolved");
      if (!checked) expect(describeRelease(r, 24)).not.toMatch(/well again|was checked/);
    }
    expect(describeRelease(last, 24)).toBe("1.2 was taken back. Visitors got 1.0 again, and it was checked.");
  });
  it("says what became of a version that was kept, and of one that never started", () => {
    expect(describeRelease(GOOD.at(-1)!, 24)).toBe("1.1 stayed good, and it was kept. From then on, visitors got 1.1.");
    for (const phase of ["explaining", "ended"] as const) {
      const text = describeRelease({ ...last, phase, outcome: "never_served" }, 24);
      expect(text).toMatch(/never reached a visitor/);
      expect(text).not.toMatch(/taken back|well again/);
    }
  });
  it("says where visitors are at every moment of a watch", () => {
    for (const r of [...BAD, ...GOOD].filter(isGoing)) expect(describeRelease(r, 24)).toMatch(/isitors|Everyone|taken back/);
  });
  it("never words an unresolved end as a success", () => {
    const text = describeRelease({ ...last, outcome: "needs_person" }, 24);
    expect(text).toMatch(/needs a person/);
    expect(text).not.toMatch(/checked|back in/);
  });
  it("asks only the one who started it whether to keep a version", () => {
    const asked = GOOD.find((r) => r.question && !r.question.answered)!;
    expect(describeRelease(asked, 24, true)).toMatch(/Do you want to keep it\?$/);
    expect(describeRelease(asked, 24)).toMatch(/The person who started it now says whether to keep it\.$/);
  });
  it("claims no result for a release that was cut short, and says whether visitors had seen it", () => {
    for (const outcome of ["stopped", "interrupted"] as const) {
      expect(describeRelease({ ...last, outcome }, 24)).toMatch(/no result\. Visitors went back to 1\.0\.$/);
      expect(describeRelease({ ...BAD[at("learning")], phase: "ended", outcome }, 24)).toMatch(/no result\. No visitor was ever sent to 1\.2\.$/);
    }
  });
});

describe("the picture", () => {
  const draw = (r: Release) => {
    const { container } = render(<ReleasePicture release={r} />);
    return (role: string) => ({ node: container.querySelector(`[data-node="${role}"]`)!, edge: container.querySelector(`[data-edge="${role}"]`)! });
  };
  it("shows visitors on the version that really gets them, at every moment", () => {
    for (const r of BAD) {
      const { container, unmount } = render(<ReleasePicture release={r} />);
      const serving = container.querySelectorAll('[data-active="true"]');
      expect(serving).toHaveLength(1);
      expect(serving[0]).toHaveAttribute("data-edge", r.serving === r.version ? "v2" : "v1");
      unmount();
    }
  });
  it("draws test requests to both versions, but visitors to one", () => {
    const part = draw(BAD[at("watching")]);
    for (const role of ["v1", "v2"]) expect(part(role).edge.querySelector("[data-dots]")).not.toBeNull();
    expect(part("v2").node).toHaveAttribute("data-tone", "bad");
    expect(part("v1").node).toHaveAttribute("data-tone", "muted");
  });
  it("turns green only at the end, once the old version was checked", () => {
    expect(draw(BAD[at("recovering")])("v1").node).toHaveAttribute("data-tone", "cool");
    expect(draw(last)("v1").node).toHaveAttribute("data-tone", "ok");
    expect(draw({ ...last, outcome: "needs_person" })("v1").node).toHaveAttribute("data-tone", "bad");
  });
  it("stands still while a recording is paused", () => {
    const { container } = render(<ReleasePicture release={BAD[at("watching")]} moving={false} />);
    const dots = [...container.querySelectorAll<SVGElement>("[data-dots]")];
    expect(dots.map((d) => d.style.animationPlayState)).toEqual(["paused", "paused", "paused"]);
  });
  it("shows no result for a version that was not asked", () => {
    const r = BAD[at("learning")];
    expect(r.windows.at(-1)!.sides.v2.requests).toBe(0);
    const { node, edge } = draw(r)("v2");
    expect(node).not.toHaveTextContent(/failed|p95/);
    expect(edge.querySelector("[data-dots]")).toBeNull();
    expect(describeCheck(r, r.windows.at(-1))).not.toContain("requests to 1.2");
  });
  it("says the same in words", () => {
    expect(describeCheck(last, last.windows.find((w) => w.state === "rollback"))).toMatch(/requests to 1\.2 failed.*requests to 1\.0 failed.*That is a bad check for 1\.2\./);
    expect(describeCheck(last, last.windows[0])).toMatch(/still learning/);
  });
});

describe("the thread", () => {
  it("names the AI, says how sure each explanation is, and opens what it rests on", () => {
    const { container } = render(<Thread entries={last.thread} facts={last.facts} />);
    const helper = container.querySelector<HTMLElement>('[data-who="helper"]')!;
    expect(helper).toHaveTextContent("Helper, an AI");
    expect(helper).toHaveTextContent("Its reading of the record");
    expect(helper.className).toContain("border-dashed");
    const finding = screen.getByText(/^The suspect is the change/).closest("li")!;
    expect(finding).toHaveTextContent("Direct evidence");
    fireEvent.click(within(finding).getByText(/^What this rests on/));
    expect(within(finding).getByText(/subtitle = book\["subtitle"\]\.strip\(\)/)).toBeVisible();
  });
  it("leaves out facts that it does not have", () => {
    render(<Thread entries={[{ ...last.thread.at(-1)!, facts: ["m99"] }]} facts={{}} />);
    expect(screen.queryByText(/What this rests on/)).toBeNull();
  });
  it("calls the person You only for that person", () => {
    const { rerender } = render(<Thread entries={last.thread.slice(0, 1)} facts={{}} />);
    expect(screen.getByText("You")).toBeInTheDocument();
    rerender(<Thread entries={last.thread.slice(0, 1)} facts={{}} you="A person" />);
    expect(screen.queryByText("You")).toBeNull();
  });
  it("writes times as minutes and seconds", () => expect([clock(0), clock(9.8), clock(84)]).toEqual(["0:00", "0:09", "1:24"]));
});

describe("what was really wrong", () => {
  it("is not said before a release is over", () => {
    for (const r of [...BAD, ...GOOD]) expect(compare(r) === null).toBe(isGoing(r));
  });
  it("agrees with the guardian and the rules on every recorded release", async () => {
    expect(RECORDED.map((o) => o.value)).toEqual(["1.1", "1.2", "1.3", "1.4"]);
    for (const { value } of RECORDED) {
      const recording = await loadRecorded(value);
      const found = compare(momentOf(recording, secondsOf(recording)))!;
      expect([value, found.guardian.right, found.rules.right]).toEqual([value, true, true]);
    }
  });
  it("says so when the guardian or the rules were wrong", () => {
    expect(compare({ ...last, version: "1.1" })).toMatchObject({ guardian: { text: "Took it back.", right: false }, rules: { text: "Named book_page.py.", right: false } });
    expect(compare({ ...last, outcome: "kept", thread: [] })).toMatchObject({ guardian: { text: "Called it good.", right: false }, rules: { text: "Blamed nothing.", right: false }, helper: null });
  });
  it("does not call a doubt right or wrong, and makes no claim about a release without a result", () => {
    const doubt = last.thread.map((e) => (e.kind === "finding" ? { ...e, basis: "not_sure" as const } : e));
    expect(compare({ ...last, thread: doubt })!.rules).toEqual({ text: "Were not sure.", right: null });
    for (const outcome of ["interrupted", "stopped", "needs_person"] as const) {
      const found = compare({ ...last, outcome, thread: [] })!;
      expect([found.guardian.right, found.rules.right]).toEqual([null, null]);
    }
    expect(compare({ ...last, version: "9.9" })).toBeNull();
  });
});

const answers = vi.fn<(url: string, init: RequestInit) => Response | Promise<Response>>();
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));
const Where = () => <output data-testid="address">{useLocation().search}</output>;
const address = () => new URLSearchParams(screen.getByTestId("address").textContent!);
const show = (to: string) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[to]}>
        <main><ReleasePage /></main>
        <Announcer />
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  );
const said = () => document.querySelector("[data-announcer]")!.textContent;
/** Everything that is on the page, without what is only said. */
const page = () => within(screen.getByRole("main"));
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  answers.mockReset();
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => answers(url, init));
  vi.stubGlobal("scrollTo", () => {});
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("arriving", () => {
  const stands = () => screen.getByRole("group", { name: "How it stands" });
  /** In small steps, because each moment sets the clock for the next one. */
  const play = async (ms: number) => {
    for (let t = 0; t < ms; t += 500) await pass(500);
  };

  it("plays a recorded release by itself, and wakes nobody", async () => {
    show("/");
    await screen.findByRole("button", { name: "Pause" });
    expect(stands()).toHaveTextContent("Recorded");
    expect(screen.queryByText("What was really wrong")).toBeNull();
    await play(20_000);
    expect(stands()).toHaveTextContent("Taken back, recovered");
    expect(screen.getByText("What was really wrong")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Replay" })).toBeInTheDocument();
    expect(said()).toBe(""); // nobody asked it to talk
    expect(answers).not.toHaveBeenCalled();
  });

  it("can be stopped, moved and played again, and is then also read out", async () => {
    show("/");
    await screen.findByRole("button", { name: "Pause" });
    press("Pause");
    const before = stands().textContent;
    await play(5000);
    expect(stands()).toHaveTextContent(before!);
    const slider = screen.getByRole("slider", { name: "Time" });
    fireEvent.change(slider, { target: { value: String(bad.frames.findIndex((f) => f.phase === "recovering")) } });
    expect(stands()).toHaveTextContent(/1\.2 went bad/);
    expect(slider).toHaveAttribute("aria-valuetext", expect.stringMatching(/^1:01\. 1\.2 went bad/));
    expect(said()).toBe(""); // a slider says its own place
    press("Continue");
    await play(20_000);
    expect(said()).toBe(last.thread.at(-1)!.text);
    press("Replay");
    expect(stands()).toHaveTextContent("Recorded");
    expect(screen.queryByText("What was really wrong")).toBeNull();
  });

  it("shows the end at once to somebody who asked for less motion", async () => {
    vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.includes("reduce") }));
    show("/");
    await screen.findByRole("button", { name: "Replay" });
    expect(stands()).toHaveTextContent("Taken back, recovered");
  });

  it("has the questions that were asked then, with the answers that came", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    show("/");
    const [question, answer] = bad.answers[0];
    fireEvent.click(await screen.findByText(question.text));
    expect(screen.getByText(answer.text)).toBeVisible();
  });

  it("plays another recording when one is chosen, and the live form begins with that release", async () => {
    answers.mockImplementation(() => json(room(null)));
    show("/");
    const choose = await screen.findByRole("combobox", { name: "Recording" });
    choose.focus();
    fireEvent.change(choose, { target: { value: "1.4" } });
    await waitFor(() => expect(stands()).toHaveTextContent("Release 1.4"));
    expect(screen.getByRole("combobox", { name: "Recording" })).toHaveFocus();
    expect(address().get("recorded")).toBe("1.4");
    press("Try it live");
    await screen.findByText("Choose a release");
    expect(screen.getByRole("radio", { name: /^1\.4,/ })).toBeChecked();
    fireEvent.click(screen.getByRole("link", { name: "Watch a recording" }));
    await waitFor(() => expect(stands()).toHaveTextContent("Release 1.4"));
  });

  it("shows the usual recording when the address names one that does not exist", async () => {
    show("/?recorded=9.9");
    await waitFor(() => expect(stands()).toHaveTextContent("Release 1.2"));
  });
});

const PAST = { lasting: true, trouble: null, releases: [] };
const LIMITS = { releases: 20, left: 13, next_at: null };
function room(release: Release | null, more: Partial<Room> = {}): Room {
  const { app, releases, watch_windows } = bad.room;
  return { boot: "one", app, releases, watch_windows, release, limits: LIMITS, history: PAST, ...more };
}

describe("the live room", () => {
  const live = async (to = "/?live=1") => {
    show(to);
    await pass(300);
  };
  const posts = () => answers.mock.calls.filter(([, init]) => init.method === "POST").map(([url, init]) => ({ url, body: JSON.parse(String(init.body)), key: new Headers(init.headers).get("X-Guardian-Key") }));

  it("keeps the recording on the page while the guardian wakes up, and then changes by itself", async () => {
    answers.mockImplementation(() => new Response("", { status: 502 }));
    show("/");
    fireEvent.click(await screen.findByRole("button", { name: "Try it live" }));
    await pass(10_000);
    expect(page().getByText(/^Waking the guardian/)).toBeInTheDocument();
    expect(said()).toMatch(/^Waking the guardian/);
    expect(screen.getByRole("group", { name: "How it stands" })).toHaveTextContent("Recorded");
    expect(screen.queryByText("This didn’t load")).toBeNull();
    answers.mockImplementation(() => json(room(null)));
    await pass(3500);
    expect(screen.getByText("Choose a release")).toBeInTheDocument();
    expect(screen.queryByText("Recorded")).toBeNull();
    expect(said()).toBe("The guardian is awake.");
    expect(screen.getByRole("main")).toHaveFocus();
  });

  it("gives up after a while, says why, and can be asked to try again", async () => {
    answers.mockImplementation(() => { throw new TypeError("Failed to fetch"); });
    await live();
    await pass(WAKE_LIMIT_MS + 6000);
    expect(screen.getByRole("alert")).toHaveTextContent(/does not answer.*hours for this month/);
    expect(screen.getByRole("group", { name: "How it stands" })).toHaveTextContent("Release 1.2");
    const calls = answers.mock.calls.length;
    await pass(30_000);
    expect(answers.mock.calls.length).toBe(calls); // it lets the service sleep
    answers.mockImplementation(() => json(room(null)));
    press("Try again");
    await pass(500);
    expect(screen.getByText("Choose a release")).toBeInTheDocument();
  });

  it("says so when the guardian is still an older one than the page, which is updated first", async () => {
    const { limits: _, ...older } = room(null);
    answers.mockImplementation(() => json(older));
    await live();
    await waitFor(() => expect(screen.getByText(/older than this page/)).toBeInTheDocument());
    await pass(60_000);
    expect(answers).toHaveBeenCalledTimes(1); // it changes only when somebody updates it
    answers.mockImplementation(() => json(room(null)));
    press("Try again");
    await waitFor(() => expect(screen.getByText("Choose a release")).toBeInTheDocument());
  });

  it("lets anybody start a release, and only the one who did decides about it", async () => {
    const asked = { ...GOOD.find((r) => r.question && !r.question.answered)!, id: 11 };
    let now: Release | null = null;
    answers.mockImplementation((url, init) => {
      if (init.method === "POST" && url.endsWith("/releases")) return json({ ...(now = asked), ticket: "the-ticket" }, 201);
      if (init.method === "POST") now = { ...asked, question: { ...asked.question!, answered: true } };
      return json(url.endsWith("/room") ? room(now) : now);
    });
    await live();
    expect(screen.queryByLabelText(/key/)).toBeNull();
    expect(screen.getByText(/releases are left/)).toHaveTextContent("13 of today’s 20 releases are left");
    fireEvent.click(screen.getByRole("radio", { name: /^1\.1,/ }));
    press("Start release 1.1");
    await pass(300);
    expect(address().get("release")).toBe("11");
    expect(screen.getByText("Needs your answer")).toBeInTheDocument();
    expect(screen.getByText("You")).toBeInTheDocument();
    press("Go back to 1.0");
    await pass(300);
    expect(posts()).toEqual([
      { url: "/guardian/api/releases", body: { version: "1.1" }, key: null },
      { url: "/guardian/api/releases/11/decision", body: { question: asked.question!.id, keep: false, ticket: "the-ticket" }, key: null },
    ]);
    expect(screen.queryByRole("button", { name: "Keep 1.1" })).toBeNull();
    expect(address().toString() + document.body.innerHTML).not.toContain("the-ticket");
  });

  it("shows a release that somebody else started, without the buttons to decide about it", async () => {
    answers.mockImplementation(() => json(room(null)));
    await live();
    await pass(60_000);
    const asked = { ...GOOD.find((r) => r.question && !r.question.answered)!, id: 12 };
    answers.mockImplementation(() => json(room(asked)));
    await pass(16_000);
    expect(screen.getByText("Waits for an answer")).toBeInTheDocument();
    expect(screen.getByText(/Somebody else started the release/)).toBeInTheDocument();
    expect(screen.getByText("A person")).toBeInTheDocument();
    expect(screen.getByText(/Without an answer, visitors go back to/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Keep|Go back/ })).toBeNull();
  });

  it("shows the release of somebody who was quicker, and an empty form after it", async () => {
    let now: Release | null = null;
    answers.mockImplementation((_, init) => {
      if (init.method !== "POST") return json(room(now));
      now = { ...BAD[at("watching")], id: 13 };
      return json({ detail: "Release 1.2 is still going on." }, 409);
    });
    await live();
    press("Start release 1.2");
    await pass(300);
    expect(screen.getByText(/Somebody else started the release/)).toBeInTheDocument();
    now = { ...last, id: 13 };
    await pass(2000);
    press("New release");
    await pass(300);
    expect(screen.getByRole("button", { name: "Start release 1.2" })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps a release open when it is over and the next one starts, and offers that one", async () => {
    const [mine, next] = [{ ...last, id: 21 }, { ...BAD[at("learning")], id: 22, version: "1.4" }];
    answers.mockImplementation(() => json(room({ ...BAD[at("watching")], id: 21 })));
    await live();
    expect(address().get("release")).toBe("21");
    answers.mockImplementation(() => json(room(mine)));
    await pass(2000);
    fireEvent.change(screen.getByLabelText("Your question"), { target: { value: "Why did" } });
    answers.mockImplementation((url) => (url.endsWith("/room") ? json(room(next)) : json({}, 500)));
    await pass(16_000);
    expect(screen.getByText("Taken back, recovered")).toBeInTheDocument();
    expect(screen.getByLabelText("Your question")).toHaveValue("Why did"); // nothing typed is lost
    expect(said()).toBe("Release 1.4 has started.");
    press("Watch it");
    await pass(300);
    expect(address().get("release")).toBe("22");
    expect(screen.getByText("Going on now")).toBeInTheDocument();
  });

  it("asks for the key only where a limit is reached, sends it in a header and nowhere else, and says when it is wrong", async () => {
    let answer = json({ detail: "5 releases a day are the most for one internet connection. The next one is possible in 3 hours." }, 429);
    answers.mockImplementation((_, init) => (init.method === "POST" ? answer.clone() : json(room(null))));
    await live();
    expect(screen.queryByLabelText("The owner’s key")).toBeNull();
    press("Start release 1.2");
    await pass(300);
    expect(screen.getByRole("alert")).toHaveTextContent(/5 releases a day.*in 3 hours/);
    const key = screen.getByLabelText("The owner’s key");
    expect(screen.getByRole("alert").compareDocumentPosition(key)).toBe(Node.DOCUMENT_POSITION_FOLLOWING); // first why, and then the field
    fireEvent.change(key, { target: { value: "my-key" } });
    answer = json({ detail: "That is not the key of this guardian." }, 401);
    press("Start release 1.2");
    await pass(300);
    expect(screen.getByLabelText("The owner’s key")).toHaveAccessibleDescription("That is not the key of this guardian.");
    expect(posts().at(-1)).toEqual({ url: "/guardian/api/releases", body: { version: "1.2" }, key: "my-key" });
    expect(JSON.stringify({ ...localStorage, ...sessionStorage }) + document.body.innerHTML.replace(/value="my-key"/g, "")).not.toContain("my-key");
    fireEvent.change(screen.getByLabelText("The owner’s key"), { target: { value: "my-other-key" } });
    expect(screen.getByLabelText("The owner’s key")).toHaveValue("my-other-key"); // it stays while somebody types
    expect(screen.getByLabelText("The owner’s key")).not.toHaveAccessibleDescription(/not the key/);
  });

  it("says when the next release is possible once all of today are used up", async () => {
    answers.mockImplementation(() => json(room(null, { limits: { releases: 20, left: 0, next_at: "2026-12-28T09:30:00+00:00" } })));
    await live();
    expect(screen.getByText(/are used up/)).toHaveTextContent(/Today’s 20 releases are used up\. The next one can start on 2\d Dec/);
    expect(screen.getByLabelText("The owner’s key")).toBeInTheDocument();
  });

  it("says that it cannot see the release when the connection is lost, and does not present old news as the present", async () => {
    answers.mockImplementation(() => json(room({ ...BAD[at("watching")], id: 31 })));
    await live();
    answers.mockImplementation(() => { throw new TypeError("Failed to fetch"); });
    await pass(2000);
    expect(screen.getByRole("alert")).toHaveTextContent(/cannot see the guardian right now/);
    answers.mockImplementation(() => json(room({ ...last, id: 31 })));
    await pass(3500);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByText("Taken back, recovered")).toBeInTheDocument();
  });

  it("keeps what was chosen when the guardian had fallen asleep under the open page", async () => {
    let awake = true;
    answers.mockImplementation(() => (awake ? json(room(null)) : json({}, 502)));
    await live();
    const chosen = () => screen.getByRole("radio", { name: /^1\.3,/ });
    fireEvent.click(chosen());
    awake = false;
    press("Start release 1.3");
    await waitFor(() => expect(screen.getByText(/cannot see the guardian/)).toBeInTheDocument());
    awake = true;
    await pass(3000);
    await waitFor(() => expect(screen.queryByText(/cannot see the guardian/)).toBeNull());
    expect(screen.getByText(/had fallen asleep. Press start again/)).toBeInTheDocument();
    expect(chosen()).toBeChecked();
  });

  it("calls a release interrupted when the guardian was restarted in the middle of it", async () => {
    answers.mockImplementation(() => json(room({ ...BAD[at("watching")], id: 41 })));
    await live();
    answers.mockImplementation((url) => (url.endsWith("/room") ? json(room(null, { boot: "two" })) : json({ detail: "That release is not in the guardian's memory." }, 404)));
    await pass(2000);
    expect(screen.getByRole("alert")).toHaveTextContent(/restarted in the middle of release 1\.2.*no result/); // and no second one
    expect(screen.getByText("Choose a release")).toBeInTheDocument();
    expect(screen.queryByText(/recovered|stayed good/i)).toBeNull();
  });

  it("stops asking some time after a release is over, so that the guardian can sleep", async () => {
    answers.mockImplementation(() => json(room({ ...last, id: 51 })));
    await live();
    await pass(QUIET_LIMIT_MS + 20_000);
    const calls = answers.mock.calls.length;
    expect(calls).toBeLessThan(50);
    await pass(QUIET_LIMIT_MS);
    expect(answers.mock.calls.length).toBe(calls);
  });

  it("opens a past release in the same view, and goes on to a new one from there", async () => {
    const past = { ...last, id: 7, outcome: "interrupted" as const };
    answers.mockImplementation((url) => json(url.endsWith("/releases/7") ? past : room(null, { history: { ...PAST, releases: [past] } })));
    await live("/?live=1&release=7");
    await pass(300); // the room, and then the release
    expect(page().getByText(/restarted in the middle of this release, so there is no result/)).toBeInTheDocument();
    expect(said()).toMatch(/^Release 1\.2, subtitles on the book page\. The guardian was restarted/);
    expect(screen.queryByText("Choose a release")).toBeNull();
    press("New release");
    await pass(300);
    expect(page().queryByText(/restarted in the middle of this release/)).toBeNull();
    expect(screen.getByText("Choose a release")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /^1\.2/ })).toBeInTheDocument();
  });

  it("shows an answer to the one who asked, under what was asked before", async () => {
    const [question, reply] = bad.answers[0];
    answers.mockImplementation((_, init) => (init.method === "POST" ? json({ who: reply.who, text: reply.text, kind: "answer", facts: [] }) : json(room({ ...last, id: 61 }))));
    await live("/?live=1&release=61");
    press(question.text);
    await pass(500);
    expect(posts()).toEqual([{ url: "/guardian/api/releases/61/questions", body: { text: question.text }, key: null }]);
    const panel = screen.getByRole("heading", { name: "Ask about this release" }).closest("section")!;
    expect([...panel.querySelectorAll('[data-part="entry"]')].map((e) => e.getAttribute("data-who"))).toEqual(["you", "helper"]);
    expect(within(panel).getByText(reply.text)).toBeInTheDocument();
    expect(said()).toBe(reply.text);
  });

  it("keeps a question that got no answer, so that it can be sent again", async () => {
    answers.mockImplementation((_, init) => (init.method === "POST" ? json({ detail: "20 questions a day are the most for one internet connection. The next one is possible in 3 hours." }, 429) : json(room({ ...last, id: 62 }))));
    await live("/?live=1&release=62");
    const field = screen.getByLabelText("Your question");
    fireEvent.change(field, { target: { value: "Was it the cache?" } });
    press("Ask");
    expect(field).toHaveValue("");
    await pass(300);
    expect(field).toHaveValue("Was it the cache?");
    expect(field).toHaveAccessibleDescription(/20 questions a day/);
    expect(screen.getByLabelText("The owner’s key")).toBeInTheDocument();
  });
});
