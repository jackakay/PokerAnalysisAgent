export type Message = {
  id: string;
  role: "user" | "assistant";
  text: string;
};

/**
 * Placeholder until the analysis agent exists. Replace the body with a call to
 * the backend; the chat UI only needs the reply text.
 */
export async function getReply(messages: Message[]): Promise<string> {
  void messages;
  await new Promise((resolve) => setTimeout(resolve, 700));
  return "This is a placeholder reply. The analysis agent isn't connected yet, so I can't look at your hands.";
}
