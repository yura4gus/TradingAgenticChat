/**
 * useChatData — composite hook returning UI state from Recoil.
 *
 * Phase 5: Extracted from chat-client.ts.
 */

import { useRecoilValue } from "recoil";

import {
  actionState,
  askUserState,
  connectedState,
  elementState,
  loadingState,
} from "../chat-atoms";
import type { ITasklistElement } from "../chat-types";

export function useChatData() {
  const actions = useRecoilValue(actionState);
  const askUser = useRecoilValue(askUserState);
  const connected = useRecoilValue(connectedState);
  const loading = useRecoilValue(loadingState);
  const elements = useRecoilValue(elementState);

  return {
    actions,
    askUser,
    callFn: undefined,
    chatSettingsDefaultValue: {},
    chatSettingsInputs: undefined,
    chatSettingsValue: {},
    connected,
    disabled: !connected,
    elements,
    error: connected === false ? true : undefined,
    loading,
    tasklists: [] as ITasklistElement[],
  };
}
