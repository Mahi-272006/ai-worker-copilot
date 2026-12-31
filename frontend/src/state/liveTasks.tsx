import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import type { TaskReport, UUID } from '../backendTypes';
import { ApiError } from '../services/client';
import { taskApi } from '../services/tasks';
import { isUuid } from '../uuid';

type TaskListState =
  | { status: 'unavailable' | 'loading'; tasks: []; error: null }
  | { status: 'ready'; tasks: TaskReport[]; error: null }
  | { status: 'error'; tasks: []; error: string };

type LiveTasks = TaskListState & { refreshTasks: () => Promise<void>; refreshAfterChange: () => Promise<void> };
const Context = createContext<LiveTasks | null>(null);

export function useLiveTasks() {
  const value = useContext(Context);
  if (!value) throw new Error('LiveTasksProvider is required.');
  return value;
}

/** Scoped to the supplied worker ID by the provider's key in App. */
export function LiveTasksProvider({ workerId, children }: { workerId?: UUID; children: ReactNode }) {
  const [state, setState] = useState<TaskListState>({
    status: isUuid(workerId) ? 'loading' : 'unavailable', tasks: [], error: null,
  });
  const inFlight = useRef<Promise<void> | null>(null);
  const refreshTasks = useCallback((): Promise<void> => {
    if (!isUuid(workerId)) return Promise.resolve();
    if (inFlight.current) return inFlight.current;
    setState({ status: 'loading', tasks: [], error: null });
    const request = taskApi.list(workerId).then((summary) => {
      if (!summary || !Array.isArray(summary.tasks)) throw new Error('The API returned an invalid task list.');
      setState({ status: 'ready', tasks: summary.tasks, error: null });
    }).catch((error: unknown) => setState({ status: 'error', tasks: [], error: error instanceof ApiError
        ? `${error.message} (HTTP ${error.status})`
        : error instanceof Error ? error.message : 'Could not load tasks.' }))
      .finally(() => { inFlight.current = null; });
    inFlight.current = request;
    return request;
  }, [workerId]);

  const refreshAfterChange = useCallback(async () => {
    // A request begun before a write may contain the previous task state.
    if (inFlight.current) await inFlight.current;
    await refreshTasks();
  }, [refreshTasks]);

  useEffect(() => { void refreshTasks(); }, [refreshTasks]);
  return <Context.Provider value={{ ...state, refreshTasks, refreshAfterChange }}>{children}</Context.Provider>;
}
