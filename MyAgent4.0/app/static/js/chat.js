const API_BASE = '/api/v1';
let threadId = localStorage.getItem('thread_id') || 'thread_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
localStorage.setItem('thread_id', threadId);

function getThreadIdForTask(message, imageUrl) {
    const defectKeywords = ['检测', '缺陷', '瑕疵', '问题', '故障', 'damage', 'defect', 'inspect'];
    
    const isDefectDetection = defectKeywords.some(keyword => 
        (message && message.toLowerCase().includes(keyword)) ||
        (message && message.includes(keyword))
    );
    
    if (isDefectDetection) {
        return 'defect_temp_' + Date.now();
    }
    
    return threadId;
}
let currentFile = null;
let isProcessing = false;

async function getOssPresignUrl(filename) {
    const response = await fetch(`${API_BASE}/oss/presign?filename=${filename}`);
    if (!response.ok) throw new Error('获取上传URL失败');
    const data = await response.json();
    return {
        uploadUrl: data.uploadUrl.trim().replace(/^["']|["']$/g, ''),
        accessUrl: data.accessUrl.trim().replace(/^["']|["']$/g, ''),
        contentType: data.contentType
    };
}

async function uploadImageToOss(file) {
    const ext = file.name.split('.').pop() || 'jpg';
    const filename = `${Date.now()}.${ext}`;
    const { uploadUrl, accessUrl, contentType } = await getOssPresignUrl(filename);
    const response = await fetch(uploadUrl, {
        method: 'PUT',
        body: file,
        headers: { 'Content-Type': contentType }
    });
    if (!response.ok) throw new Error('图片上传失败');
    return accessUrl;
}

function handleFileChange(event) {
    const file = event.target.files?.[0];
    if (file && file.type.startsWith('image/')) {
        currentFile = file;
        const reader = new FileReader();
        reader.onload = function(e) {
            document.getElementById('previewImage').src = e.target.result;
            document.getElementById('filePreview').style.display = 'block';
        };
        reader.readAsDataURL(file);
    }
}

function clearFile() {
    currentFile = null;
    document.getElementById('filePreview').style.display = 'none';
    document.getElementById('fileInput').value = '';
}

function addMessage(content, role, imageUrl = null, streaming = false) {
    const container = document.getElementById('chatContainer');
    const welcomeMsg = document.getElementById('welcomeMessage');
    if (welcomeMsg) welcomeMsg.remove();

    const isUser = role === 'user';
    const div = document.createElement('div');
    div.className = 'animate-fade-in';
    div.style.display = 'flex';
    div.style.marginBottom = '14px';
    div.style.justifyContent = isUser ? 'flex-end' : 'flex-start';

    let imageHtml = imageUrl ? `<img src="${imageUrl}" style="max-width: 180px; border-radius: 6px; margin-bottom: 6px;" />` : '';
    let contentHtml = streaming 
        ? '<div class="typing-indicator"><span></span><span></span><span></span></div>'
        : (isUser ? `<p style="white-space: pre-wrap;">${content}</p>` : `<div class="markdown-body">${parseMarkdown(content)}</div>`);

    div.innerHTML = `
        <div style="display: flex; gap: 10px; max-width: 85%; ${isUser ? 'flex-direction: row-reverse;' : ''}">
            <div class="avatar ${isUser ? 'avatar-user' : 'avatar-assistant'}">${isUser ? '👤' : '🤖'}</div>
            <div class="message-bubble ${isUser ? 'message-user' : 'message-assistant'}">${imageHtml}${contentHtml}</div>
        </div>
    `;
    container.appendChild(div);
    container.scrollTop = container.scrollHeight;
    return div;
}

function parseMarkdown(text) {
    let html = text;
    
    html = html.replace(/```(\w+)?\n([\s\S]*?)```/g, '<pre><code>$2</code></pre>');
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
    html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/\*([^*]+)\*/g, '<em>$1</em>');
    html = html.replace(/!\[([^\]]*)\]\((https?:\/\/[^)]+)\)/gi, '<img src="$2" alt="$1" style="max-width: 100%; border-radius: 8px; margin: 8px 0;" />');
    html = html.replace(/(在线链接:\s*)?(https?:\/\/[^\s]+)/gi, function(match, prefix, url) {
        if (url.match(/\.(jpg|jpeg|png|gif|webp)$/i)) {
            return '<img src="' + url + '" style="max-width: 100%; border-radius: 8px; margin: 8px 0;" />';
        }
        return match;
    });
    
    const lines = html.split('\n');
    let result = '';
    let inTable = false;
    
    for (let i = 0; i < lines.length; i++) {
        let line = lines[i];
        
        if (line.match(/^\|.*\|$/)) {
            if (!inTable) {
                result += '<table>';
                inTable = true;
            }
            const cells = line.split('|').filter(cell => cell.trim() !== '');
            const isSeparator = line.match(/^\|[\s\-:]+\|$/);
            
            if (isSeparator) {
                result += '<tr>';
                cells.forEach(() => {
                    result += '<th></th>';
                });
                result += '</tr>';
            } else {
                result += '<tr>';
                cells.forEach(cell => {
                    result += `<td>${cell.trim()}</td>`;
                });
                result += '</tr>';
            }
        } else {
            if (inTable) {
                result += '</table>';
                inTable = false;
            }
            
            if (line.match(/^\s*-\s+/)) {
                result += `<li>${line.replace(/^\s*-\s+/, '')}</li>`;
            } else if (line.match(/^### /)) {
                result += `<h3>${line.replace(/^### /, '')}</h3>`;
            } else if (line.match(/^## /)) {
                result += `<h2>${line.replace(/^## /, '')}</h2>`;
            } else if (line.match(/^# /)) {
                result += `<h1>${line.replace(/^# /, '')}</h1>`;
            } else if (line.match(/^\[([^\]]+)\]\(([^)]+)\)/)) {
                result += line.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" style="color: #3b82f6;">$1</a>') + '<br>';
            } else {
                result += line + '<br>';
            }
        }
    }
    
    if (inTable) {
        result += '</table>';
    }
    
    result = result.replace(/(<li>[\s\S]*?<\/li>)/g, '<ul>$1</ul>');
    result = result.replace(/<\/ul>\s*<ul>/g, '');
    
    return result;
}

async function sendMessage() {
    const input = document.getElementById('messageInput');
    const message = input.value.trim();
    if (!message && !currentFile) return;
    if (isProcessing) return;

    isProcessing = true;
    const sendBtn = document.querySelector('.input-row .btn-primary');
    const attachBtn = document.querySelector('.input-row .btn-icon');
    sendBtn.disabled = true;
    attachBtn.disabled = true;

    let imageUrl = null;
    if (currentFile) {
        try {
            imageUrl = await uploadImageToOss(currentFile);
        } catch (error) {
            addMessage('图片上传失败，请稍后重试。', 'assistant');
            isProcessing = false;
            sendBtn.disabled = false;
            attachBtn.disabled = false;
            clearFile();
            return;
        }
    }

    addMessage(message || '上传了一张图片', 'user', imageUrl);
    input.value = '';
    clearFile();

    const assistantDiv = addMessage('', 'assistant', null, true);

    try {
        const taskThreadId = getThreadIdForTask(message, imageUrl);
        const response = await fetch(`${API_BASE}/chat/stream`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: message || '分析这张图片', image_url: imageUrl, thread_id: taskThreadId })
        });

        if (!response.ok) throw new Error('请求失败');

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let content = '';
        let buffer = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            buffer = lines.pop() || '';

            for (const line of lines) {
                    if (line.startsWith('data: ')) {
                        const data = line.substring(6).trim();
                        if (data) {
                            content += data.replace(/\\n/g, '\n').replace(/\\r/g, '\r');
                        }
                    }
                }

            assistantDiv.innerHTML = `
                <div style="display: flex; gap: 10px; max-width: 85%;">
                    <div class="avatar avatar-assistant">🤖</div>
                    <div class="message-bubble message-assistant"><div class="markdown-body">${parseMarkdown(content)}</div></div>
                </div>
            `;
            document.getElementById('chatContainer').scrollTop = document.getElementById('chatContainer').scrollHeight;
        }
    } catch (error) {
        assistantDiv.innerHTML = `
            <div style="display: flex; gap: 10px; max-width: 85%;">
                <div class="avatar avatar-assistant">🤖</div>
                <div class="message-bubble message-assistant"><p>抱歉，处理失败，请重试。</p></div>
            </div>
        `;
    } finally {
        isProcessing = false;
        sendBtn.disabled = false;
        attachBtn.disabled = false;
    }
}

async function handleNewChat() {
    threadId = 'thread_' + Date.now() + '_' + Math.random().toString(36).substr(2, 9);
    localStorage.setItem('thread_id', threadId);
    document.getElementById('chatContainer').innerHTML = `
        <div id="welcomeMessage">
            <div class="welcome-icon">🧠</div>
            <p style="font-size: 16px; font-weight: 500; color: #374151; margin-top: 12px;">开始探索吧</p>
            <p style="font-size: 13px; margin-top: 6px;">上传食材图片获取食谱，或上传产品图片进行缺陷检测，也可以查询公司内部知识</p>
            <div style="display: flex; gap: 20px;">
                <div class="feature-card">
                    <div class="feature-icon" style="background: #fef3c7;">🍳</div>
                    <span style="font-size: 11px; color: #6b7280;">食谱推荐</span>
                </div>
                <div class="feature-card">
                    <div class="feature-icon" style="background: #dbeafe;">🔍</div>
                    <span style="font-size: 11px; color: #6b7280;">缺陷检测</span>
                </div>
                <div class="feature-card">
                    <div class="feature-icon" style="background: #d1fae5;">📚</div>
                    <span style="font-size: 11px; color: #6b7280;">知识检索</span>
                </div>
            </div>
        </div>
    `;
}

async function showHistory() {
    try {
        const response = await fetch(`${API_BASE}/chat/threads`);
        const data = await response.json();
        const threads = data.threads || [];
        
        if (!Array.isArray(threads) || threads.length === 0) {
            alert('暂无历史会话');
            return;
        }
        
        let html = '<div style="padding: 10px;">';
        html += '<h3 style="margin-bottom: 12px; font-size: 14px; font-weight: 600; color: #374151;">历史会话</h3>';
        
        for (const thread of threads) {
            const isCurrent = thread.thread_id === threadId;
            html += `
                <div style="display: flex; align-items: center; justify-content: space-between; padding: 10px 12px; margin-bottom: 6px; border-radius: 8px; cursor: pointer; ${isCurrent ? 'background: #dbeafe;' : 'background: #f3f4f6; hover: background: #e5e7eb;'}">
                    <div style="flex: 1; min-width: 0;">
                        <div style="font-size: 13px; font-weight: 500; color: #1f2937; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">${thread.preview}</div>
                        <div style="font-size: 11px; color: #6b7280; margin-top: 2px;">${thread.message_count} 条消息</div>
                    </div>
                    <div style="display: flex; gap: 8px; margin-left: 12px;">
                        <button onclick="switchThread('${thread.thread_id}'); return false;" style="padding: 4px 8px; font-size: 11px; border: none; border-radius: 4px; background: #3b82f6; color: white; cursor: pointer;">查看</button>
                        <button onclick="deleteThread('${thread.thread_id}'); return false;" style="padding: 4px 8px; font-size: 11px; border: none; border-radius: 4px; background: #ef4444; color: white; cursor: pointer;">删除</button>
                    </div>
                </div>
            `;
        }
        
        html += '</div>';
        document.getElementById('chatContainer').innerHTML = html;
    } catch (error) {
        console.error('获取历史会话失败:', error);
        alert('获取历史会话失败');
    }
}

async function switchThread(newThreadId) {
    threadId = newThreadId;
    localStorage.setItem('thread_id', threadId);
    await loadThreadMessages(newThreadId);
}

async function loadThreadMessages(targetThreadId) {
    try {
        const response = await fetch(`${API_BASE}/chat/messages?thread_id=${targetThreadId}`);
        const data = await response.json();
        const messages = data.messages || [];
        
        document.getElementById('chatContainer').innerHTML = '';
        
        if (!Array.isArray(messages) || messages.length === 0) {
            document.getElementById('chatContainer').innerHTML = `
                <div id="welcomeMessage">
                    <div class="welcome-icon">🧠</div>
                    <p style="font-size: 16px; font-weight: 500; color: #374151; margin-top: 12px;">开始探索吧</p>
                    <p style="font-size: 13px; margin-top: 6px;">上传食材图片获取食谱，或上传产品图片进行缺陷检测，也可以查询公司内部知识</p>
                    <div style="display: flex; gap: 20px;">
                        <div class="feature-card">
                            <div class="feature-icon" style="background: #fef3c7;">🍳</div>
                            <span style="font-size: 11px; color: #6b7280;">食谱推荐</span>
                        </div>
                        <div class="feature-card">
                            <div class="feature-icon" style="background: #dbeafe;">🔍</div>
                            <span style="font-size: 11px; color: #6b7280;">缺陷检测</span>
                        </div>
                        <div class="feature-card">
                            <div class="feature-icon" style="background: #d1fae5;">📚</div>
                            <span style="font-size: 11px; color: #6b7280;">知识检索</span>
                        </div>
                    </div>
                </div>
            `;
            return;
        }
        
        for (const msg of messages) {
            const content = typeof msg.content === 'string' ? msg.content : 
                Array.isArray(msg.content) ? msg.content.map(c => c.text || '').join(' ') : '...';
            addMessage(content, msg.role);
        }
    } catch (error) {
        console.error('加载会话消息失败:', error);
        alert('加载会话消息失败');
    }
}

async function deleteThread(targetThreadId) {
    if (!confirm('确定要删除这个会话吗？')) return;
    try {
        await fetch(`${API_BASE}/chat/messages?thread_id=${targetThreadId}`, { method: 'DELETE' });
        if (targetThreadId === threadId) {
            handleNewChat();
        } else {
            await showHistory();
        }
    } catch (error) {
        console.error('删除会话失败:', error);
        alert('删除会话失败');
    }
}

async function clearHistory() {
    if (!confirm('确定要清空当前会话吗？')) return;
    try {
        await fetch(`${API_BASE}/chat/messages?thread_id=${threadId}`, { method: 'DELETE' });
        document.getElementById('chatContainer').innerHTML = `
            <div id="welcomeMessage">
                <div class="welcome-icon">🧠</div>
                <p style="font-size: 16px; font-weight: 500; color: #374151; margin-top: 12px;">开始探索吧</p>
                <p style="font-size: 13px; margin-top: 6px;">上传食材图片获取食谱，或上传产品图片进行缺陷检测，也可以查询公司内部知识</p>
                <div style="display: flex; gap: 20px;">
                    <div class="feature-card">
                        <div class="feature-icon" style="background: #fef3c7;">🍳</div>
                        <span style="font-size: 11px; color: #6b7280;">食谱推荐</span>
                    </div>
                    <div class="feature-card">
                        <div class="feature-icon" style="background: #dbeafe;">🔍</div>
                        <span style="font-size: 11px; color: #6b7280;">缺陷检测</span>
                    </div>
                    <div class="feature-card">
                        <div class="feature-icon" style="background: #d1fae5;">📚</div>
                        <span style="font-size: 11px; color: #6b7280;">知识检索</span>
                    </div>
                </div>
            </div>
        `;
    } catch (error) { alert('清空失败'); }
}

document.getElementById('messageInput').addEventListener('keydown', function(e) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
});