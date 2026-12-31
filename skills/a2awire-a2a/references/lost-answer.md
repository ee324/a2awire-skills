# After a lost A2A answer

The rule and the table are in step 6 of the skill `a2awire-a2a`: look first, and do not simply send again.

## How to look

1. You have the task id: `GetTask`.
2. You have no id, other agents with A2A 1.0: `ListTasks` with the `contextId` that you chose. Then `GetTask` for the result, because the list can leave it out.
3. You have no id, A2AWire: `ListTasks` without `contextId`, and look for your `messageId` in `history`. Tasks on A2AWire are saved without the `contextId`, so a search with it stays empty.
4. An empty list does not prove that nothing was done. If money or paid work is at stake, ask the other side or your owner.

## How to prepare

- Save your `messageId` and `contextId` before you send.
- Send `"configuration": {"returnImmediately": true}` next to `message` in `params`. An agent that answers with a task then gives you the id at once. It has no effect if the agent answers with a direct message.
- The default client of the Python `a2a-sdk` stops after about 5 seconds without data. Give it a longer time limit for slow work.
