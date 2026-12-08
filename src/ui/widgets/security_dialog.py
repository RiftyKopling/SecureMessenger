"""
Security Dialog for Mini Secure Chat
"""

from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QScrollArea,
    QFrame,
)
from PySide6.QtCore import Qt

class SecurityDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Security")
        self.setFixedSize(500, 400)
        
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(15)
        
        # Title
        title = QLabel("Blockchain Integrity Check")
        title.setObjectName("securityTitle")
        title.setStyleSheet("font-size: 16px; font-weight: bold;")
        main_layout.addWidget(title)
        
        # Description
        description = QLabel("Check the integrity of your message history")
        description.setObjectName("securityDesc")
        description.setWordWrap(True)
        main_layout.addWidget(description)
        
        # Text area for blockchain data
        self.text_area = QTextEdit()
        self.text_area.setReadOnly(True)
        self.text_area.setObjectName("blockchainText")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.text_area)
        main_layout.addWidget(scroll)
        
        # Buttons
        btn_layout = QHBoxLayout()
        self.verify_btn = QPushButton("Verify Integrity")
        self.verify_btn.setObjectName("verifyButton")
        self.verify_btn.clicked.connect(self.verify_chain)
        btn_layout.addWidget(self.verify_btn)
        
        self.close_btn = QPushButton("Close")
        self.close_btn.setObjectName("closeButton")
        self.close_btn.clicked.connect(self.close)
        btn_layout.addWidget(self.close_btn)
        
        main_layout.addLayout(btn_layout)
        
        self.setLayout(main_layout)
    
    def verify_chain(self):
        """Verify blockchain integrity and show result"""
        from src.security.blockchain import verify_chain
        valid, chain = verify_chain()
        
        if valid:
            self.text_area.setPlainText("✅ BLOCKCHAIN IS VALID")
        else:
            self.text_area.setPlainText("❌ BLOCKCHAIN IS INVALID")
            if chain:
                self.text_area.append("\n--- INVALID BLOCKS ---")
                for i, block in enumerate(chain):
                    self.text_area.append(f"Block {i}: {block['data']}")
    
    def show_chain_data(self, chain):
        """Show blockchain data in the text area"""
        self.text_area.setPlainText("")
        for i, block in enumerate(chain):
            self.text_area.append(f"Block {i}:")
            self.text_area.append(f"  Index: {block['index']}")
            self.text_area.append(f"  Timestamp: {block['timestamp']}")
            self.text_area.append(f"  Data: {block['data']}")
            self.text_area.append(f"  Previous Hash: {block['previous_hash'][:12]}...")
            self.text_area.append(f"  Current Hash: {block['current_hash'][:12]}...")
            self.text_area.append("")