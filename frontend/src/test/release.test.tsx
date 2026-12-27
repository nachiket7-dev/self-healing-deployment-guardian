import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ReleasePicture } from "@/components/release/ReleasePicture";
import { Thread } from "@/components/release/Thread";
import bad from "@/lib/recordings/1.2.json";
import good from "@/lib/recordings/1.1.json";
import { clock, describeCheck, describeRelease, isGoing, type Release, type Room } from "@/lib/release";
import { QUIET_LIMIT_MS, WAKE_LIMIT_MS } from "@/lib/room";
import { ReleasePage } from "@/pages/ReleasePage";

/** Every moment of the recorded releases, as the page got them. */
const moments = ([rec, name]: [typeof bad | typeof good, string]) =>
  rec.frames.map(({ at_s, windows, facts, ...frame }, i) => ({
    name: `${name}, moment ${i} at ${at_s} s`,
    r: { ...rec.release, ...frame, id: 1, windows: rec.release.windows.slice(0, windows), facts: Object.fromEntries(facts.map((k) => [k, (rec.release.facts as Record<string, unknown>)[k]])) } as unknown as Release,
  }));
const BAD = moments([bad, "broken"]).map((m) => m.r);
const GOOD = moments([good, "good"]).map((m) => m.r);
const last = BAD.at(-1)!;
const at = (phase: string) => BAD.map((r) => r.phase).lastIndexOf(phase as Release["phase"]);

describe("the sentence at the top", () => {
  it("never says that the old version is well before that was checked", () => {
    for (const r of BAD) {
      const checked = r.windows.some((w) => w.state === "resolved");
      if (!checked) expect(describeRelease(r, 24)).not.toMatch(/well again|was checked/);
    }
    expect(describeRelease(last, 24)).toBe("1.2 was taken back. 1.0 is serving again, and it was checked.");
  });
  it("says where visitors are at every moment of a watch", () => {
    for (const r of [...BAD, ...GOOD].filter(isGoing)) expect(describeRelease(r, 24)).toMatch(/isitors|Everyone|taken back/);
  });
  it("never words an unresolved end as a success", () => {
    const text = describeRelease({ ...last, outcome: "needs_person" }, 24);
    expect(text).toMatch(/needs a person/);
    expect(text).not.toMatch(/checked|back in/);
  });
  it("does not claim a result for a release that stopped", () => expect(describeRelease({ ...last, outcome: "stopped" }, 24)).toMatch(/no result/));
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
  it("writes times as minutes and seconds", () => expect([clock(0), clock(9.8), clock(84)]).toEqual(["0:00", "0:09", "1:24"]));
});

describe("the page and the guardian", () => {
  const room = (release: Release | null, boot = "one"): Room => ({ boot, ...(bad.room as unknown as Omit<Room, "boot" | "release">), release });
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
  const answers = vi.fn<(url: string, init: RequestInit) => Response>();
  const show = (address = "/release?live=1") =>
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={[address]}><ReleasePage /></MemoryRouter>
      </QueryClientProvider>,
    );
  const pass = (ms: number) => act(() => vi.advanceTimersByTimeAsync(ms));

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

  it("does not wake the guardian before someone asks", async () => {
    answers.mockReturnValue(json(room(null)));
    show("/release");
    await pass(5000);
    expect(answers).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Try it live" }));
    await waitFor(() => expect(screen.getByText("Choose a release")).toBeInTheDocument());
  });

  it("waits while the guardian wakes up, and then goes on by itself", async () => {
    answers.mockImplementation(() => new Response("", { status: 502 }));
    show();
    await pass(10_000);
    expect(screen.getByRole("heading", { name: "Waking the guardian" })).toBeInTheDocument();
    expect(screen.queryByText("This didn’t load")).toBeNull();
    answers.mockImplementation(() => json(room(null)));
    await pass(3500);
    expect(screen.getByText("Choose a release")).toBeInTheDocument();
  });

  it("gives up after a while, says so, and can be asked to try again", async () => {
    answers.mockImplementation(() => { throw new TypeError("Failed to fetch"); });
    show();
    await pass(WAKE_LIMIT_MS + 6000);
    const calls = answers.mock.calls.length;
    await pass(30_000);
    expect(answers.mock.calls.length).toBe(calls); // it lets the service sleep
    answers.mockImplementation(() => json(room(null)));
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    await pass(500);
    expect(screen.getByText("Choose a release")).toBeInTheDocument();
  });

  it("sends the key in a header and nowhere else, and says when it is wrong", async () => {
    answers.mockImplementation((_, init) => (init.method === "POST" ? json({ detail: "That is not the key of this guardian." }, 401) : json(room(null))));
    show();
    await pass(300);
    fireEvent.change(screen.getByLabelText("Your key"), { target: { value: "my-key" } });
    fireEvent.click(screen.getByRole("button", { name: "Start release 1.1" }));
    await pass(300);
    expect(screen.getByLabelText("Your key")).toHaveAccessibleDescription("That is not the key of this guardian.");
    const [url, init] = answers.mock.calls.at(-1)!;
    expect(new Headers(init.headers).get("X-Guardian-Key")).toBe("my-key");
    expect(url + init.body).not.toContain("my-key");
    expect(JSON.stringify({ ...localStorage, ...sessionStorage }) + document.body.innerHTML.replace(/value="my-key"/g, "")).not.toContain("my-key");
    fireEvent.change(screen.getByLabelText("Your key"), { target: { value: "my-other-key" } });
    expect(screen.getByLabelText("Your key")).not.toHaveAccessibleDescription(/not the key/);
  });

  it("says that it cannot see the release when the connection is lost, and does not present old news as the present", async () => {
    answers.mockImplementation(() => json(room(BAD[at("watching")])));
    show();
    await pass(300);
    answers.mockImplementation(() => { throw new TypeError("Failed to fetch"); });
    await pass(2000);
    expect(screen.getByRole("alert")).toHaveTextContent(/cannot see the guardian right now/);
    answers.mockImplementation(() => json(room(last)));
    await pass(3500);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByText("Taken back, recovered")).toBeInTheDocument();
  });

  it("calls a release interrupted when the guardian was restarted in the middle of it", async () => {
    answers.mockImplementation(() => json(room(BAD[at("watching")])));
    show();
    await pass(300);
    answers.mockImplementation(() => json(room(null, "two")));
    await pass(2000);
    expect(screen.getByRole("alert")).toHaveTextContent(/restarted in the middle of release 1\.2.*no result/);
    expect(screen.queryByText(/recovered|stayed good/i)).toBeNull();
  });

  it("shows a release that someone else starts while the page is open", async () => {
    answers.mockImplementation(() => json(room(null)));
    show();
    await pass(60_000);
    expect(screen.getByText("Choose a release")).toBeInTheDocument();
    answers.mockImplementation(() => json(room(BAD[at("watching")])));
    await pass(16_000);
    expect(screen.getByText("Going on now")).toBeInTheDocument();
  });

  it("stops asking some time after a release is over, so that the guardian can sleep", async () => {
    answers.mockImplementation(() => json(room(last)));
    show();
    await pass(QUIET_LIMIT_MS + 20_000);
    const calls = answers.mock.calls.length;
    expect(calls).toBeLessThan(50);
    await pass(QUIET_LIMIT_MS);
    expect(answers.mock.calls.length).toBe(calls);
  });

  it("asks a question with the key, and shows the answer when it comes", async () => {
    const [question, reply] = bad.answers[0] as unknown as Release["thread"];
    let release = last;
    answers.mockImplementation((_, init) => {
      if (init.method !== "POST") return json(room(release));
      release = { ...last, thread: [...last.thread, question, reply] };
      return json({ asked: true }, 202);
    });
    show();
    await pass(300);
    fireEvent.change(screen.getByLabelText("Your key"), { target: { value: "k" } });
    fireEvent.click(screen.getByRole("button", { name: question.text }));
    await pass(500);
    const sent = answers.mock.calls.find(([, init]) => init.method === "POST")!;
    expect(sent[0]).toBe("/guardian/api/releases/1/questions");
    expect(screen.getByText(reply.text)).toBeInTheDocument();
  });
});
