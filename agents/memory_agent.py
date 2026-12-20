"""
Memory Agent - Manages system memory and knowledge storage
"""
from datetime import datetime
from core.message import Message
from core.config import MIN_CONFIDENCE, MSG_TYPE_RESPONSE
from memory.topics import keywords
from memory.vector_store import VectorStore

class MemoryAgent:
    """
    Agent responsible for managing long-term memory
    """
    
    def __init__(self, name="MemoryAgent", logger=None):
        """
        Initialize the Memory Agent
        
        Args:
            name (str): Agent name
            logger: System logger instance
        """
        self.name = name
        self.logger = logger
        
        # Initialize memory stores
        self.vector_store = VectorStore()
        self.conversation_memory = []
        self.knowledge_base = {}
        self.agent_state_memory = {}
        self.memory_id_counter = 0
    
    def process_message(self, message):
        """
        Process incoming message for memory operations
        
        Args:
            message (Message): Incoming message
            
        Returns:
            Message: Response message
        """
        if self.logger:
            self.logger.log_message(
                message.sender, 
                self.name, 
                message.msg_type, 
                message.payload
            )
        
        operation = message.payload.get("operation", "retrieve")
        
        if operation == "store":
            result = self._store_memory(message.payload)
            status = "stored"
        elif operation == "retrieve":
            result = self._retrieve_memory(message.payload)
            status = "retrieved"
        elif operation == "search":
            result = self._search_memory(message.payload)
            status = "searched"
        elif operation == "recall":
            result = self._recall_topics(message.payload.get("topics", []))
            status = "recalled"
        else:
            result = {"error": f"Unknown operation: {operation}"}
            status = "error"
        
        # Log response
        if self.logger:
            summary = f"Memory operation: {operation} - {status}"
            confidence = 0.95 if status != "error" else 0.0
            self.logger.log_agent_response(self.name, summary, confidence)
        
        # Create response
        response = Message(
            sender=self.name,
            recipient=message.sender,
            msg_type=MSG_TYPE_RESPONSE,
            payload={
                "operation": operation,
                "result": result,
                "status": status
            }
        )
        
        return response
    
    def _store_memory(self, payload):
        """
        Store information in memory
        
        Args:
            payload (dict): Storage request payload
            
        Returns:
            dict: Storage result
        """
        memory_type = payload.get("memory_type", "conversation")
        content = payload.get("content", "")
        metadata = payload.get("metadata", {})
        
        memory_id = f"mem_{self.memory_id_counter}"
        self.memory_id_counter += 1
        
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        memory_record = {
            "id": memory_id,
            "type": memory_type,
            "content": content,
            "metadata": metadata,
            "timestamp": timestamp
        }
        
        # Store in appropriate memory
        if memory_type == "conversation":
            self.conversation_memory.append(memory_record)
        elif memory_type == "knowledge":
            topic = metadata.get("topic", "general")
            if topic not in self.knowledge_base:
                self.knowledge_base[topic] = []
            self.knowledge_base[topic].append(memory_record)
        elif memory_type == "agent_state":
            agent_name = metadata.get("agent", "unknown")
            if agent_name not in self.agent_state_memory:
                self.agent_state_memory[agent_name] = []
            self.agent_state_memory[agent_name].append(memory_record)
        
        # Add to vector store for similarity search
        search_text = f"{metadata.get('topic', '')} {metadata.get('query', '')} {content}"
        self.vector_store.add(memory_id, search_text)
        
        if self.logger:
            self.logger.log_memory_operation(
                "STORE",
                f"Stored {memory_type} memory (ID: {memory_id})"
            )
        
        return {
            "memory_id": memory_id,
            "status": "stored",
            "memory_type": memory_type
        }
    
    def _retrieve_memory(self, payload):
        """
        Retrieve specific memory by ID or criteria
        
        Args:
            payload (dict): Retrieval request payload
            
        Returns:
            dict: Retrieved memories
        """
        memory_type = payload.get("memory_type", "all")
        limit = payload.get("limit", 10)
        
        results = []
        
        if memory_type == "conversation" or memory_type == "all":
            results.extend(self.conversation_memory[-limit:])
        
        if memory_type == "knowledge" or memory_type == "all":
            for topic_memories in self.knowledge_base.values():
                results.extend(topic_memories)
        
        if memory_type == "agent_state" or memory_type == "all":
            for agent_memories in self.agent_state_memory.values():
                results.extend(agent_memories)
        
        # Newest first. IDs count up, while timestamps only have whole seconds.
        results.sort(key=lambda x: int(x["id"].split("_")[1]), reverse=True)
        results = results[:limit]
        
        if self.logger:
            self.logger.log_memory_operation(
                "RETRIEVE",
                f"Retrieved {len(results)} memories of type {memory_type}"
            )
        
        return {
            "memories": results,
            "count": len(results)
        }
    
    def _search_memory(self, payload):
        """
        Search memory using keywords or vector similarity
        
        Args:
            payload (dict): Search request payload
            
        Returns:
            dict: Search results
        """
        query = payload.get("query", "")
        search_type = payload.get("search_type", "hybrid")
        limit = payload.get("limit", 5)
        
        memory_type = payload.get("memory_type", "all")
        found = {}

        # Vector similarity search
        if search_type in ["vector", "hybrid"]:
            found.update(self.vector_store.search(query, top_k=self.vector_store.size()))

        # Keyword search. A memory found both ways keeps its better score.
        if search_type in ["keyword", "hybrid"]:
            for memory in self._keyword_search(query):
                found[memory["id"]] = max(found.get(memory["id"], 0), memory["match_score"])

        # The vector search always returns its nearest entries, however far away
        # they are, so weak matches are dropped here.
        results = []
        for memory_id, score in found.items():
            memory_record = self._find_memory_by_id(memory_id)
            if score >= MIN_CONFIDENCE and memory_type in ("all", memory_record["type"]):
                memory_record["similarity_score"] = score
                results.append(memory_record)

        # Sort by similarity score
        results.sort(key=lambda x: x["similarity_score"], reverse=True)
        results = results[:limit]

        if self.logger:
            self.logger.log_memory_operation(
                "SEARCH",
                f"Found {len(results)} memories for query: '{query}'"
            )
        
        return {
            "query": query,
            "results": results,
            "count": len(results)
        }
    
    def knows(self, topics):
        """Check if every one of these topics was researched earlier"""
        return bool(topics) and all(topic in self.knowledge_base for topic in topics)

    def _recall_topics(self, topics):
        """
        Get the latest knowledge about topics researched earlier

        Args:
            topics (list): Topic names

        Returns:
            dict: One memory per known topic
        """
        memories = [self.knowledge_base[t][-1] for t in topics if t in self.knowledge_base]
        return {"memories": memories, "count": len(memories)}

    def _find_memory_by_id(self, memory_id):
        """Find memory record by ID"""
        # Search in all memory stores
        for memory in self.conversation_memory:
            if memory["id"] == memory_id:
                return memory.copy()
        
        for topic_memories in self.knowledge_base.values():
            for memory in topic_memories:
                if memory["id"] == memory_id:
                    return memory.copy()
        
        for agent_memories in self.agent_state_memory.values():
            for memory in agent_memories:
                if memory["id"] == memory_id:
                    return memory.copy()
        
        return None
    
    def _keyword_search(self, query):
        """
        Perform keyword-based search

        Args:
            query (str): Search query

        Returns:
            list: Matching memories with the share of query words they contain
        """
        query_words = set(keywords(query))
        if not query_words:
            return []

        all_memories = list(self.conversation_memory)
        for store in (self.knowledge_base, self.agent_state_memory):
            for memories in store.values():
                all_memories.extend(memories)

        results = []
        for memory in all_memories:
            metadata = memory["metadata"]
            text = f"{metadata.get('topic', '')} {metadata.get('query', '')} {memory['content']}"
            overlap = query_words.intersection(keywords(text))
            if overlap:
                results.append({**memory, "match_score": len(overlap) / len(query_words)})

        return results

    def store_conversation(self, user_query, agent_name, response, metadata=None):
        """
        Convenience method to store conversation
        
        Args:
            user_query (str): User query
            agent_name (str): Agent that processed it
            response (str): Response given
            metadata (dict): Additional metadata
        """
        meta = metadata or {}
        meta.update({
            "query": user_query,
            "agent": agent_name
        })
        
        payload = {
            "memory_type": "conversation",
            "content": response,
            "metadata": meta
        }
        
        return self._store_memory(payload)
    
    def store_knowledge(self, topic, content, source, confidence, agent_name):
        """
        Convenience method to store knowledge
        
        Args:
            topic (str): Knowledge topic
            content (str): Knowledge content
            source (str): Information source
            confidence (float): Confidence score
            agent_name (str): Agent that produced it
        """
        payload = {
            "memory_type": "knowledge",
            "content": content,
            "metadata": {
                "topic": topic,
                "source": source,
                "confidence": confidence,
                "agent": agent_name
            }
        }
        
        return self._store_memory(payload)
    
    def get_statistics(self):
        """
        Get memory statistics
        
        Returns:
            dict: Memory statistics
        """
        return {
            "conversation_count": len(self.conversation_memory),
            "knowledge_topics": len(self.knowledge_base),
            "total_knowledge": sum(len(v) for v in self.knowledge_base.values()),
            "agent_states": len(self.agent_state_memory),
            "vector_store_size": self.vector_store.size()
        }
    
    def get_capabilities(self):
        """
        Return agent capabilities
        
        Returns:
            dict: Agent capabilities
        """
        return {
            "name": self.name,
            "role": "Memory Management",
            "capabilities": [
                "Store conversation history",
                "Store knowledge with provenance",
                "Store agent state information",
                "Vector similarity search",
                "Keyword search",
                "Hybrid search strategies",
                "Memory retrieval by type and criteria"
            ],
            "memory_types": ["conversation", "knowledge", "agent_state"]
        }
