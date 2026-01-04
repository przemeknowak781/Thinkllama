/**
 * API service for backend communication
 */

import type { TaskRequest, TaskResponse, TaskState, ModelInfo } from '../types';

const API_BASE_URL = 'http://localhost:8000';

class ApiService {
    private baseUrl: string;

    constructor(baseUrl: string = API_BASE_URL) {
        this.baseUrl = baseUrl;
    }

    async healthCheck(): Promise<any> {
        const response = await fetch(`${this.baseUrl}/api/health`);
        if (!response.ok) {
            throw new Error('Health check failed');
        }
        return response.json();
    }

    async listModels(): Promise<ModelInfo[]> {
        const response = await fetch(`${this.baseUrl}/api/models`);
        if (!response.ok) {
            throw new Error('Failed to fetch models');
        }
        return response.json();
    }

    async createTask(request: TaskRequest): Promise<TaskResponse> {
        const response = await fetch(`${this.baseUrl}/api/task`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
            },
            body: JSON.stringify(request),
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Failed to create task');
        }

        return response.json();
    }

    async getTask(taskId: string): Promise<TaskState> {
        const response = await fetch(`${this.baseUrl}/api/task/${taskId}`);
        if (!response.ok) {
            throw new Error('Failed to fetch task');
        }
        return response.json();
    }

    async pauseTask(taskId: string): Promise<TaskResponse> {
        const response = await fetch(`${this.baseUrl}/api/task/${taskId}/pause`, {
            method: 'POST',
        });

        if (!response.ok) {
            throw new Error('Failed to pause task');
        }

        return response.json();
    }

    async resumeTask(taskId: string): Promise<TaskResponse> {
        const response = await fetch(`${this.baseUrl}/api/task/${taskId}/resume`, {
            method: 'POST',
        });

        if (!response.ok) {
            throw new Error('Failed to resume task');
        }

        return response.json();
    }
}

export const apiService = new ApiService();
