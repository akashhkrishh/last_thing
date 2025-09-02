// src/components/Chatbot.tsx
import { useState, useEffect, useRef } from 'react'; 
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { ScrollArea } from "./ui/scroll-area";
import { Send, Bot, User, Loader2, MessageCircle, X } from 'lucide-react';
import MarkdownViewer from './MarkDownViewer';

const API_BASE_URL = "http://127.0.0.1:5000";

interface Message {
  sender: 'user' | 'bot';
  text: string;
}

interface ChatbotProps {
  analysisContext: string;
  // This prop controls visibility from the parent
  isVisible: boolean;
}

export default function Chatbot({ analysisContext, isVisible }: ChatbotProps) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isOpen, setIsOpen] = useState(false);

  const scrollAreaRef = useRef<HTMLDivElement>(null);

  // Initialize with a welcome message when it becomes visible
  useEffect(() => {
    if (isVisible && analysisContext) {
      setMessages([
        {
          sender: 'bot',
          text: "Here is the summary of your analysis. Feel free to ask any follow-up questions about these results."
        }
      ]);
    }
  }, [isVisible, analysisContext]);

  // Auto-scroll to the bottom on new messages
  useEffect(() => {
    if (isOpen) {
        const scrollArea = scrollAreaRef.current;
        if (scrollArea) {
            setTimeout(() => {
                scrollArea.scrollTo({ top: scrollArea.scrollHeight, behavior: 'smooth' });
            }, 100);
        }
    }
  }, [messages, isOpen]);

  const handleSendMessage = async () => {
    if (!input.trim()) return;

    const userMessage: Message = { sender: 'user', text: input };
    const updatedMessages = [...messages, userMessage];
    setMessages(updatedMessages);

    const currentInput = input;
    setInput('');
    setIsLoading(true);

    try {
        const response = await fetch(`${API_BASE_URL}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                chat_history: messages,
                analysis_context: analysisContext,
                question: currentInput,
            }),
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.error || 'Failed to get a response from the bot.');
        }

        const data = await response.json();
        const botResponse: Message = { sender: 'bot', text: data.response };
        setMessages(prev => [...prev, botResponse]);

    } catch (error) {
        console.error("Chat API error:", error);
        const errorResponse: Message = { sender: 'bot', text: 'Sorry, I encountered an error. Please try again.' };
        setMessages([...updatedMessages, errorResponse]);
    } finally {
        setIsLoading(false);
    }
  };

  if (!isVisible) {
    return null;
  }

  return (
    <>
      {/* Floating Toggle Button */}
      <div className="fixed bottom-4 right-4 z-50">
        <Button
          className="rounded-full w-16 h-16 flex items-center justify-center shadow-lg"
          onClick={() => setIsOpen(!isOpen)}
          aria-label={isOpen ? "Close chat" : "Open chat"}
        >
          {isOpen ? <X className="w-7 h-7" /> : <MessageCircle className="w-7 h-7" />}
        </Button>
      </div>

      {/* Chat Window */}
      {isOpen && (
        <div className="fixed bottom-24 right-4 z-50 w-full max-w-sm">
          <div className="bg-white border rounded-lg shadow-xl h-[32rem] flex flex-col">
            <header className="p-4 border-b bg-gray-50 rounded-t-lg">
                <h3 className="font-semibold text-center">Chat with Analyst</h3>
            </header>
            <ScrollArea className="flex-grow p-4" ref={scrollAreaRef}>
              <div className="space-y-6">
                {messages.map((msg, index) => (
                  <div key={index} className={`flex items-start gap-3 ${msg.sender === 'user' ? 'justify-end' : ''}`}>
                    {msg.sender === 'bot' && <div className="p-2 rounded-full bg-blue-500 text-white flex-shrink-0"><Bot className="w-5 h-5" /></div>}
                    <div className={`rounded-lg p-3 max-w-xs text-sm shadow-md ${msg.sender === 'bot' ? 'bg-blue-50 text-blue-900' : 'bg-green-100 text-green-900'}`}>
                        <MarkdownViewer markdown={msg.text} />
                    </div>
                    {msg.sender === 'user' && <div className="p-2 rounded-full bg-green-500 text-white flex-shrink-0"><User className="w-5 h-5" /></div>}
                  </div>
                ))}
                {isLoading && (
                  <div className="flex items-start gap-3">
                    <div className="p-2 rounded-full bg-blue-500 text-white"><Bot className="w-5 h-5" /></div>
                    <div className="rounded-lg p-3 max-w-sm bg-blue-50 text-blue-900 shadow-md">
                      <div className="flex items-center gap-2">
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <p className="text-sm">Thinking...</p>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </ScrollArea>
            <div className="p-4 border-t bg-gray-50 rounded-b-lg">
              <div className="flex items-center gap-2">
                <Input
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyPress={(e) => e.key === 'Enter' && !isLoading && handleSendMessage()}
                  placeholder="Ask about the results..."
                  disabled={isLoading}
                  className="flex-grow"
                />
                <Button onClick={handleSendMessage} disabled={isLoading || !input.trim()} aria-label="Send message">
                  {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
