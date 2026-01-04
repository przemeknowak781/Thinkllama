/**
 * WebSocket hook for real-time updates
 */

import { useEffect, useRef, useState, useCallback } from 'react';
import type { WebSocketMessage } from '../types';

const WS_BASE_URL = 'http://localhost:8000';

interface UseWebSocketOptions {
    taskId: string;
    onMessage?: (message: WebSocketMessage) => void;
    onConnect?: () => void;
    onDisconnect?: () => void;
    onError?: (error: Error) => void;
}

export function useWebSocket({ taskId, onMessage, onConnect, onDisconnect, onError }: UseWebSocketOptions) {
    const [isConnected, setIsConnected] = useState(false);
    const socketRef = useRef<WebSocket | null>(null);

    useEffect(() => {
        if (!taskId) return;

        const wsUrl = `${WS_BASE_URL.replace('http', 'ws')}/ws/task/${taskId}`;
        const socket = new WebSocket(wsUrl);

        socket.onopen = () => {
            console.log('WebSocket connected');
            setIsConnected(true);
            onConnect?.();
        };

        socket.onclose = () => {
            console.log('WebSocket disconnected');
            setIsConnected(false);
            onDisconnect?.();
        };

        socket.onerror = (error) => {
            console.error('WebSocket error:', error);
            onError?.(new Error('WebSocket connection error'));
        };

        socket.onmessage = (event) => {
            try {
                const message: WebSocketMessage = JSON.parse(event.data);
                onMessage?.(message);
            } catch (error) {
                console.error('Failed to parse WebSocket message:', error);
            }
        };

        socketRef.current = socket;

        return () => {
            socket.close();
        };
    }, [taskId, onMessage, onConnect, onDisconnect, onError]);

    const send = useCallback((data: any) => {
        if (socketRef.current && socketRef.current.readyState === WebSocket.OPEN) {
            socketRef.current.send(JSON.stringify(data));
        }
    }, []);

    return { isConnected, send };
}
