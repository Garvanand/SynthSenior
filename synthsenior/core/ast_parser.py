"""
SynthSenior AST Parser.

Uses tree-sitter to parse source code into an Abstract Syntax Tree (AST)
and extract semantic nodes (classes, functions). This prevents "naive chunking"
and ensures that embeddings are generated for complete functional units.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from loguru import logger
from tree_sitter import Language, Parser

# Define node types we care about for different languages
LANGUAGE_CONFIGS = {
    "python": {
        "extensions": [".py"],
        "class_nodes": ["class_definition"],
        "func_nodes": ["function_definition", "async_function_definition"],
        "name_nodes": ["identifier"],
    },
    "javascript": {
        "extensions": [".js", ".jsx"],
        "class_nodes": ["class_declaration"],
        "func_nodes": ["function_declaration", "arrow_function"],
        "name_nodes": ["identifier", "property_identifier"],
    },
    "typescript": {
        "extensions": [".ts", ".tsx"],
        "class_nodes": ["class_declaration", "interface_declaration"],
        "func_nodes": ["function_declaration", "method_definition", "arrow_function"],
        "name_nodes": ["identifier", "property_identifier"],
    },
    "go": {
        "extensions": [".go"],
        "class_nodes": ["type_declaration"],
        "func_nodes": ["function_declaration", "method_declaration"],
        "name_nodes": ["identifier"],
    }
}


@dataclass
class ASTNode:
    """Represents an extracted function or class from the AST."""
    node_type: str    # 'class' or 'function'
    name: str
    code_text: str
    start_line: int
    end_line: int


class CodebaseParser:
    """Wrapper around tree-sitter for extracting semantic code chunks."""

    def __init__(self):
        self.parsers: dict[str, Parser] = {}
        self._load_languages()

    def _load_languages(self) -> None:
        """Load tree-sitter grammars. (Requires them to be pip installed)"""
        try:
            import tree_sitter_python
            lang_py = Language(tree_sitter_python.language(), "python")
            p_py = Parser()
            p_py.set_language(lang_py)
            self.parsers["python"] = p_py
        except Exception as e:
            logger.warning("Could not load tree-sitter-python: {}", e)

        try:
            import tree_sitter_javascript
            lang_js = Language(tree_sitter_javascript.language(), "javascript")
            p_js = Parser()
            p_js.set_language(lang_js)
            self.parsers["javascript"] = p_js
        except Exception as e:
            logger.warning("Could not load tree-sitter-javascript: {}", e)
            
        try:
            import tree_sitter_typescript
            lang_ts = Language(tree_sitter_typescript.language_typescript(), "typescript")
            p_ts = Parser()
            p_ts.set_language(lang_ts)
            self.parsers["typescript"] = p_ts
        except Exception as e:
            logger.warning("Could not load tree-sitter-typescript: {}", e)
            
        try:
            import tree_sitter_go
            lang_go = Language(tree_sitter_go.language(), "go")
            p_go = Parser()
            p_go.set_language(lang_go)
            self.parsers["go"] = p_go
        except Exception as e:
            logger.warning("Could not load tree-sitter-go: {}", e)

    def _detect_language(self, file_path: str) -> Optional[str]:
        """Detect language from file extension."""
        ext = os.path.splitext(file_path)[1].lower()
        for lang, config in LANGUAGE_CONFIGS.items():
            if ext in config["extensions"]:
                return lang
        return None

    def _get_node_name(self, node, name_node_types: list[str], source_bytes: bytes) -> str:
        """Extract the identifier name of a function/class."""
        for child in node.children:
            if child.type in name_node_types:
                return source_bytes[child.start_byte:child.end_byte].decode('utf-8', errors='ignore')
        return "anonymous"

    def parse_file(self, file_path: str, code_content: str) -> list[ASTNode]:
        """
        Parse a source file and extract all semantic nodes (classes/functions).
        """
        lang = self._detect_language(file_path)
        if not lang or lang not in self.parsers:
            return []

        parser = self.parsers[lang]
        config = LANGUAGE_CONFIGS[lang]
        source_bytes = code_content.encode('utf-8')
        
        try:
            tree = parser.parse(source_bytes)
        except Exception as exc:
            logger.error("Failed to parse {}: {}", file_path, exc)
            return []

        extracted_nodes: list[ASTNode] = []

        def traverse(node):
            if node.type in config["class_nodes"]:
                name = self._get_node_name(node, config["name_nodes"], source_bytes)
                text = source_bytes[node.start_byte:node.end_byte].decode('utf-8', errors='ignore')
                extracted_nodes.append(ASTNode(
                    node_type="class",
                    name=name,
                    code_text=text,
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1
                ))
            elif node.type in config["func_nodes"]:
                name = self._get_node_name(node, config["name_nodes"], source_bytes)
                text = source_bytes[node.start_byte:node.end_byte].decode('utf-8', errors='ignore')
                extracted_nodes.append(ASTNode(
                    node_type="function",
                    name=name,
                    code_text=text,
                    start_line=node.start_point[0] + 1,
                    end_line=node.end_point[0] + 1
                ))
            
            for child in node.children:
                traverse(child)

        traverse(tree.root_node)
        return extracted_nodes
