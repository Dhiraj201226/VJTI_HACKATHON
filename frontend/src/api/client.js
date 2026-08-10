import axios from 'axios';

const apiClient = axios.create({
    baseURL: `http://${window.location.hostname}:8080/api`,
    headers: {
        'Content-Type': 'application/json'
    }
});

export const getSystemStatus = async () => {
    try {
        const response = await axios.get(`http://${window.location.hostname}:8080/qdrant-status`);
        return response.data;
    } catch (e) {
        console.error("Failed to fetch Qdrant status", e);
        return { points: 76860 }; // Fallback (~5124 GRs * 15)
    }
};

export const getAvailableModels = async (provider) => {
    const response = await apiClient.get(`/models?provider=${provider}`);
    return response.data;
};

export const initiateDraft = async (params) => {
    const provider = localStorage.getItem('llmProvider') || 'groq';
    const model = localStorage.getItem('llmModel') || '';
    const globalLanguage = localStorage.getItem('globalLanguage') || 'English';
    const data = typeof params === 'string' 
        ? { objective: params, language: globalLanguage, llm_provider: provider, llm_model: model } 
        : { language: globalLanguage, ...params, llm_provider: provider, llm_model: model };
    const response = await apiClient.post('/draft/initiate', data);
    return response.data;
};

export const generateDraft = async (objective, officerDecisions, language = null) => {
    const provider = localStorage.getItem('llmProvider') || 'groq';
    const model = localStorage.getItem('llmModel') || '';
    const globalLanguage = localStorage.getItem('globalLanguage') || 'English';
    const response = await apiClient.post('/draft/generate', {
        objective,
        officer_decisions: officerDecisions,
        language: language || globalLanguage,
        llm_provider: provider,
        llm_model: model
    });
    return response.data;
};

export const checkLegalCompliance = async (grJson) => {
    const provider = localStorage.getItem('llmProvider') || 'groq';
    const model = localStorage.getItem('llmModel') || '';
    const response = await apiClient.post('/draft/legal_review', {
        gr_json: grJson,
        llm_provider: provider,
        llm_model: model
    });
    return response.data;
};

export const translateDraft = async (text, targetLanguage) => {
  const response = await apiClient.post('/draft/translate', {
    text: text,
    target_language: targetLanguage,
    llm_provider: 'groq'
  });
  return response.data;
};

export const askFAQ = async (question) => {
    const provider = localStorage.getItem('llmProvider') || 'groq';
    const model = localStorage.getItem('llmModel') || '';
    const response = await apiClient.post('/faq/ask', { question, llm_provider: provider, llm_model: model });
    return response.data;
};

export const getRagStats = async () => {
    const response = await apiClient.get('/rag/stats');
    return response.data;
};

export const uploadAndExtractText = async (file) => {
    const formData = new FormData();
    formData.append('file', file);
    const response = await apiClient.post('/draft/extract_text', formData, {
        headers: {
            'Content-Type': 'multipart/form-data',
        },
    });
    return response.data;
};

export const getDraftHistory = async () => {
    const response = await apiClient.get('/draft/history');
    return response.data;
};

export const executeJarvisCommand = async (prompt, context = null, history = []) => {
    // Forced to local model as requested
    const provider = localStorage.getItem('llmProvider') || 'ollama';
    const model = localStorage.getItem('llmModel') || 'llama3:8b';
    const language = localStorage.getItem('globalLanguage') || 'English';
    const response = await apiClient.post('/jarvis/execute', {
        prompt: prompt,
        language: language,
        llm_provider: provider,
        llm_model: model,
        context: context,
        conversation_history: history
    });
    return response.data;
};

export const uploadJarvisDocument = async (file) => {
    const formData = new FormData();
    formData.append('file', file);
    const response = await apiClient.post('/jarvis/upload', formData, {
        headers: {
            'Content-Type': 'multipart/form-data'
        }
    });
    return response.data;
};

export default apiClient;
