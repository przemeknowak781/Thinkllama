/**
 * TypeScript types for the multi-agent reasoning system
 */

export enum AgentType {
    ORCHESTRATOR = 'orchestrator',
    CODER = 'coder',
    VERIFIER = 'verifier',
    TESTER = 'tester',
}

export enum TaskStatus {
    PENDING = 'pending',
    RUNNING = 'running',
    PAUSED = 'paused',
    COMPLETED = 'completed',
    FAILED = 'failed',
}

export enum StepStatus {
    PENDING = 'pending',
    IN_PROGRESS = 'in_progress',
    COMPLETED = 'completed',
    FAILED = 'failed',
}

export interface ReasoningStep {
    step_id: string;
    agent_type: AgentType;
    status: StepStatus;
    input_prompt: string;
    output?: string;
    timestamp: string;
    duration_ms?: number;
    metadata?: Record<string, any>;
}

export interface CodeGeneration {
    code: string;
    language: string;
    explanation?: string;
    iteration: number;
}

export interface VerificationResult {
    passed: boolean;
    score: number;
    issues: string[];
    suggestions: string[];
    feedback?: string;
}

export interface CodeTestResult {
    passed: boolean;
    return_code?: number | null;
    stdout?: string | null;
    stderr?: string | null;
    duration_ms?: number | null;
    language: string;
    note?: string | null;
    test_code?: string | null;
    result?: string | null;
}

export interface FeedbackLoop {
    iteration: number;
    code_generation: CodeGeneration;
    verification: VerificationResult;
    test_result?: CodeTestResult;
    timestamp: string;
}

export type LogLevel = 'debug' | 'info' | 'warning' | 'error';

export interface LogEntry {
    log_id: string;
    task_id: string;
    level: LogLevel;
    source: string;
    message: string;
    data?: Record<string, any>;
    timestamp: string;
}

export interface TaskState {
    task_id: string;
    description: string;
    status: TaskStatus;
    created_at: string;
    updated_at: string;
    max_iterations: number;
    temperature: number;
    current_iteration: number;
    reasoning_steps: ReasoningStep[];
    feedback_loops: FeedbackLoop[];
    tester_results: CodeTestResult[];
    logs: LogEntry[];
    final_code?: CodeGeneration;
    final_verification?: VerificationResult;
    error?: string;
}

export interface TaskRequest {
    description: string;
    max_iterations?: number;
    temperature?: number;
    additional_context?: string;
}

export interface TaskResponse {
    task_id: string;
    status: TaskStatus;
    message: string;
}

export interface WebSocketMessage {
    event: 'step_update' | 'task_status' | 'error' | 'completion' | 'log';
    task_id: string;
    data: Record<string, any>;
    timestamp: string;
}

export interface ModelInfo {
    name: string;
    size?: string;
    modified_at?: string;
}
