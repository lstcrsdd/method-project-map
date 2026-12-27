let lastMessage: string | undefined;

export default function log(message: string): void {
  lastMessage = message;
  console.log(message);
}

export function latestMessage() { return lastMessage; }
