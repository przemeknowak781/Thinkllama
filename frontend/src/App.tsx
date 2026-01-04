/**
 * Main App component - orchestrates all UI components
 */

import { useState, useCallback } from 'react';
import { Brain, Sparkles } from 'lucide-react';
import { TaskInput } from './components/TaskInput';
import { AgentMonitor } from './components/AgentMonitor';
import { OutputViewer } from './components/OutputViewer';
import { FeedbackLoopViewer } from './components/FeedbackLoop';
import { ControlPanel } from './components/ControlPanel';
import { LogConsole } from './components/LogConsole';
import { useWebSocket } from './hooks/useWebSocket';
import { apiService } from './services/api';
import type { TaskRequest, TaskState, WebSocketMessage, LogEntry } from './types';

function App() {
    const [currentTask, setCurrentTask] = useState<TaskState | null>(null);
    const [isProcessing, setIsProcessing] = useState(false);
    const latestTestResult =
        currentTask?.tester_results?.[currentTask.tester_results.length - 1] ||
        currentTask?.feedback_loops?.[currentTask.feedback_loops.length - 1]?.test_result ||
        null;

    // WebSocket connection for real-time updates
    const { isConnected } = useWebSocket({
        taskId: currentTask?.task_id || '',
        onMessage: useCallback((message: WebSocketMessage) => {
            if (message.event === 'log') {
                const logEntry = message.data as LogEntry;
                setCurrentTask((prev) => {
                    if (!prev) return prev;
                    const nextLogs = [...(prev.logs || []), logEntry].slice(-500);
                    return { ...prev, logs: nextLogs };
                });
                return;
            }

            if (message.event === 'step_update' || message.event === 'task_status' || message.event === 'completion' || message.event === 'error') {
                if (currentTask?.task_id) {
                    apiService.getTask(currentTask.task_id).then(setCurrentTask);
                }
            }
        }, [currentTask?.task_id]),
    });

    const handleTaskSubmit = async (request: TaskRequest) => {
        try {
            setIsProcessing(true);
            const response = await apiService.createTask(request);

            // Fetch initial task state
            const task = await apiService.getTask(response.task_id);
            setCurrentTask(task);

        } catch (error) {
            console.error('Failed to create task:', error);
            alert('Nie udało się utworzyć zadania. Sprawdź czy backend działa.');
        } finally {
            setIsProcessing(false);
        }
    };

    const handlePause = async () => {
        if (!currentTask) return;

        try {
            await apiService.pauseTask(currentTask.task_id);
            const updatedTask = await apiService.getTask(currentTask.task_id);
            setCurrentTask(updatedTask);
        } catch (error) {
            console.error('Failed to pause task:', error);
        }
    };

    const handleResume = async () => {
        if (!currentTask) return;

        try {
            await apiService.resumeTask(currentTask.task_id);
            const updatedTask = await apiService.getTask(currentTask.task_id);
            setCurrentTask(updatedTask);
        } catch (error) {
            console.error('Failed to resume task:', error);
        }
    };

    return (
        <div className="min-h-screen bg-dark-900">
            {/* Header */}
            <header className="border-b border-dark-700 bg-dark-800/50 backdrop-blur-sm sticky top-0 z-10">
                <div className="max-w-7xl mx-auto px-6 py-4">
                    <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                            <div className="p-2 bg-accent-primary/10 rounded-lg">
                                <Brain size={28} className="text-accent-primary" />
                            </div>
                            <div>
                                <h1 className="text-2xl font-bold text-gray-100">Multi-Agent Reasoning System</h1>
                                <p className="text-sm text-gray-400">Ollama • Gemma 3 • CodeLlama 7B</p>
                            </div>
                        </div>

                        {isConnected && currentTask && (
                            <div className="flex items-center gap-2 px-3 py-1.5 bg-green-500/10 border border-green-500/30 rounded-lg">
                                <div className="w-2 h-2 bg-green-500 rounded-full animate-pulse"></div>
                                <span className="text-sm text-green-400 font-medium">Live</span>
                            </div>
                        )}
                    </div>
                </div>
            </header>

            {/* Main Content */}
            <main className="max-w-7xl mx-auto px-6 py-6">
                <div className="space-y-6">
                    {/* Task Input */}
                    <TaskInput
                        onSubmit={handleTaskSubmit}
                        disabled={isProcessing || (currentTask?.status === 'running')}
                    />

                    {/* Control Panel */}
                    {currentTask && (
                        <ControlPanel
                            status={currentTask.status}
                            onPause={handlePause}
                            onResume={handleResume}
                        />
                    )}

                    {/* Main Grid */}
                    {currentTask && (
                        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                            {/* Left Column - Monitoring */}
                            <div className="lg:col-span-1 space-y-6">
                                <AgentMonitor steps={currentTask.reasoning_steps} />
                                <FeedbackLoopViewer
                                    loops={currentTask.feedback_loops}
                                    currentIteration={currentTask.current_iteration}
                                />
                            </div>

                            {/* Right Column - Output */}
                            <div className="lg:col-span-2 space-y-4">
                                <div className="h-[280px]">
                                    <LogConsole logs={currentTask.logs || []} />
                                </div>
                                <div className="h-[320px]">
                                    <OutputViewer
                                        code={currentTask.final_code || null}
                                        testResult={latestTestResult}
                                    />
                                </div>
                            </div>
                        </div>
                    )}

                    {/* Empty State */}
                    {!currentTask && !isProcessing && (
                        <div className="text-center py-20">
                            <div className="inline-block p-4 bg-accent-primary/10 rounded-full mb-4">
                                <Sparkles size={48} className="text-accent-primary" />
                            </div>
                            <h2 className="text-2xl font-semibold text-gray-200 mb-2">
                                Gotowy do rozumowania
                            </h2>
                            <p className="text-gray-400 max-w-md mx-auto">
                                Wprowadź zadanie programistyczne powyżej, aby uruchomić system multi-agentowy.
                                Gemma 3 zaplanuje, CodeLlama wygeneruje kod, a system zweryfikuje wynik.
                            </p>
                        </div>
                    )}
                </div>
            </main>

            {/* Footer */}
            <footer className="border-t border-dark-700 mt-12">
                <div className="max-w-7xl mx-auto px-6 py-4">
                    <p className="text-center text-sm text-gray-500">
                        Powered by Ollama • Zbudowane z React + TypeScript + TailwindCSS
                    </p>
                </div>
            </footer>
        </div>
    );
}

export default App;
