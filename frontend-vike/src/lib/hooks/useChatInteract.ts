/**
 * useChatInteract — send messages, stop tasks.
 *
 * Phase 5: Extracted from chat-client.ts.
 */

import { useCallback } from "react";
import { useRecoilValue, useSetRecoilState } from "recoil";

import { messagesState, sessionState } from "../chat-atoms";
import type { IFileRef, IStep, StepType } from "../chat-types";

export function useChatInteract() {
  const session = useRecoilValue(sessionState);
  const setMessages = useSetRecoilState(messagesState);

  const sendMessage = useCallback(
    (message: Partial<IStep> & { output: string }, _fileReferences?: IFileRef[]) => {
      if (!session?.socket?.connected) return;

      // Add to local messages
      const step: IStep = {
        id: message.id || crypto.randomUUID?.() || `${Date.now()}`,
        name: message.name || "User",
        type: (message.type as StepType) || "user_message",
        output: message.output,
        createdAt: message.createdAt || new Date().toISOString(),
      };
      setMessages((prev) => [...prev, step]);

      // Send to backend via Socket.IO with idempotency key
      session.socket.emit("client_message", {
        message: {
          content: message.output,
          id: step.id,
          name: step.name,
          type: step.type,
          createdAt: step.createdAt,
        },
        idempotencyKey: step.id,
      });
    },
    [session, setMessages],
  );

  const stopTask = useCallback(() => {
    if (session?.socket?.connected) {
      session.socket.emit("stop");
    }
  }, [session]);

  const clear = useCallback(() => {
    if (session?.socket?.connected) {
      session.socket.emit("clear_session");
    }
  }, [session]);

  return {
    sendMessage,
    stopTask,
    clear,
    replyMessage: sendMessage,
    editMessage: () => {},
    windowMessage: () => {},
    uploadFile: () => ({ xhr: new XMLHttpRequest(), promise: Promise.resolve({ id: "" }) }),
    startAudioStream: () => {},
    sendAudioChunk: () => {},
    endAudioStream: () => {},
    setIdToResume: (() => {}) as any,
    updateChatSettings: () => {},
  };
}
