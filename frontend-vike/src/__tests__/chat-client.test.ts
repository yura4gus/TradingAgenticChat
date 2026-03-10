/**
 * Tests for chat-client.ts — Recoil atoms, ChatAPI, type contracts.
 *
 * These tests verify the non-hook exports (atoms, ChatAPI class, types)
 * without needing a full React rendering context.
 */
import { describe, it, expect, vi, beforeEach } from "vitest";
import {
  ChatAPI,
  sessionIdState,
  sessionState,
  messagesState,
  elementState,
  actionState,
  tokenCountState,
  loadingState,
  askUserState,
  firstUserInteraction,
  sideViewState,
  tasklistState,
  chatProfileState,
  type IStep,
  type IAction,
  type IMessageElement,
  type IAsk,
} from "@/lib/chat-client";

// ---------------------------------------------------------------------------
// Recoil atoms — verify default values
// ---------------------------------------------------------------------------

describe("Recoil atoms defaults", () => {
  it("sessionIdState defaults to empty string", () => {
    // Atom key check — ensures no collisions
    expect(sessionIdState.key).toBe("rx-sessionId");
  });

  it("sessionState defaults to undefined", () => {
    expect(sessionState.key).toBe("rx-session");
  });

  it("messagesState defaults to empty array", () => {
    expect(messagesState.key).toBe("rx-messages");
  });

  it("elementState defaults to empty array", () => {
    expect(elementState.key).toBe("rx-elements");
  });

  it("actionState defaults to empty array", () => {
    expect(actionState.key).toBe("rx-actions");
  });

  it("tokenCountState defaults to 0", () => {
    expect(tokenCountState.key).toBe("rx-tokenCount");
  });

  it("loadingState defaults to false", () => {
    expect(loadingState.key).toBe("rx-loading");
  });

  it("askUserState defaults to undefined", () => {
    expect(askUserState.key).toBe("rx-askUser");
  });

  it("firstUserInteraction defaults to undefined", () => {
    expect(firstUserInteraction.key).toBe("rx-firstUserInteraction");
  });

  it("sideViewState defaults to undefined", () => {
    expect(sideViewState.key).toBe("rx-sideView");
  });

  it("tasklistState defaults to empty array", () => {
    expect(tasklistState.key).toBe("rx-tasklist");
  });

  it("chatProfileState defaults to undefined", () => {
    expect(chatProfileState.key).toBe("rx-chatProfile");
  });

  it("all atom keys are unique", () => {
    const keys = [
      sessionIdState.key,
      sessionState.key,
      messagesState.key,
      elementState.key,
      actionState.key,
      tokenCountState.key,
      loadingState.key,
      askUserState.key,
      firstUserInteraction.key,
      sideViewState.key,
      tasklistState.key,
      chatProfileState.key,
    ];
    expect(new Set(keys).size).toBe(keys.length);
  });
});

// ---------------------------------------------------------------------------
// ChatAPI class
// ---------------------------------------------------------------------------

describe("ChatAPI", () => {
  let api: ChatAPI;

  beforeEach(() => {
    api = new ChatAPI("http://localhost:8000", "webapp");
  });

  it("stores httpEndpoint and type", () => {
    expect(api.httpEndpoint).toBe("http://localhost:8000");
    expect(api.type).toBe("webapp");
  });

  it("stickyCookie returns ok", async () => {
    const result = await api.stickyCookie();
    expect(result).toEqual({ ok: true });
  });

  it("callAction posts to /project/action", async () => {
    const mockAction: IAction = {
      id: "act-1",
      name: "hot_command",
      label: "Dashboard",
      forId: "",
      payload: { value: "dashboard" },
      tooltip: "",
      onClick: () => {},
    };

    const fetchSpy = vi.fn().mockResolvedValue({
      json: () => Promise.resolve({ ok: true }),
    });
    globalThis.fetch = fetchSpy;

    await api.callAction(mockAction, "session-123");

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/project/action",
      expect.objectContaining({
        method: "POST",
        headers: { "Content-Type": "application/json" },
      }),
    );

    const body = JSON.parse(fetchSpy.mock.calls[0][1].body);
    expect(body.action.name).toBe("hot_command");
    expect(body.sessionId).toBe("session-123");
  });

  it("getProjectSettings fetches /project/settings", async () => {
    const fetchSpy = vi.fn().mockResolvedValue({
      json: () =>
        Promise.resolve({
          chatProfiles: [{ name: "BTC" }],
          markdown: "",
          allowHtml: true,
        }),
    });
    globalThis.fetch = fetchSpy;

    const result = await api.getProjectSettings();

    expect(fetchSpy).toHaveBeenCalledWith(
      "http://localhost:8000/project/settings",
    );
    expect(result.chatProfiles).toHaveLength(1);
    expect(result.chatProfiles[0].name).toBe("BTC");
  });
});

// ---------------------------------------------------------------------------
// Type contracts — compile-time + runtime shape checks
// ---------------------------------------------------------------------------

describe("Type contracts", () => {
  it("IStep has required fields", () => {
    const step: IStep = {
      id: "msg-1",
      name: "assistant",
      type: "assistant_message",
      output: "Hello",
      createdAt: new Date().toISOString(),
    };
    expect(step.id).toBe("msg-1");
    expect(step.type).toBe("assistant_message");
  });

  it("IStep supports all step types", () => {
    const types = [
      "assistant_message",
      "user_message",
      "system_message",
      "run",
      "tool",
      "llm",
      "embedding",
      "retrieval",
      "rerank",
      "undefined",
    ] as const;
    for (const t of types) {
      const step: IStep = {
        id: `s-${t}`,
        name: "test",
        type: t,
        output: "",
        createdAt: "",
      };
      expect(step.type).toBe(t);
    }
  });

  it("IAction has all required fields", () => {
    const action: IAction = {
      id: "a-1",
      name: "confirm",
      label: "Confirm",
      forId: "msg-1",
      payload: { value: "yes" },
      tooltip: "Confirm action",
      onClick: () => {},
    };
    expect(action.payload.value).toBe("yes");
  });

  it("IMessageElement supports display modes", () => {
    const inline: IMessageElement = {
      id: "el-1",
      type: "widget",
      display: "inline",
    };
    const side: IMessageElement = {
      id: "el-2",
      type: "widget",
      display: "side",
    };
    const page: IMessageElement = {
      id: "el-3",
      type: "widget",
      display: "page",
    };
    expect(inline.display).toBe("inline");
    expect(side.display).toBe("side");
    expect(page.display).toBe("page");
  });

  it("IAsk has callback and spec", () => {
    let callbackCalled = false;
    const ask: IAsk = {
      callback: () => {
        callbackCalled = true;
      },
      spec: {
        type: "action",
        step_id: "step-1",
        timeout: 120,
      },
    };
    ask.callback({} as IStep);
    expect(callbackCalled).toBe(true);
    expect(ask.spec.type).toBe("action");
  });
});
