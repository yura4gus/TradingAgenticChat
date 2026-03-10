/**
 * useChatMessages — read messages from Recoil state.
 *
 * Phase 5: Extracted from chat-client.ts.
 */

import { useRecoilState, useRecoilValue } from "recoil";

import { firstUserInteraction, messagesState, sessionIdState } from "../chat-atoms";

export function useChatMessages() {
  const messages = useRecoilValue(messagesState);
  const fi = useRecoilValue(firstUserInteraction);
  const [sessionId] = useRecoilState(sessionIdState);

  return {
    messages,
    firstInteraction: fi,
    threadId: sessionId || undefined,
  };
}
