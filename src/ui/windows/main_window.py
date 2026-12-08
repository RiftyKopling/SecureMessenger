
import uuid
from pathlib import Path

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QFrame,
    QMessageBox,
    QFileDialog,
    QPushButton,
    QDialog,
)
from PySide6.QtCore import Qt

from src.ui.screen_utils import fit_to_screen
from src.network.server_config import load_server_config
from src.security.encryption import TextEncryption
from src.security.file_encryption import FileEncryption
from src.security.dongle import verify_dongle
from src.security.dongle_monitor import (
    get_dongle_monitor,
    stop_dongle_monitoring,
    start_dongle_monitoring,
)
from src.network.client import MessengerClient
from src.database.db import (
    save_message,
    get_conversation,
    save_media_message,
    get_media_conversation,
    save_group_message,
    get_group_messages,
)
from src.ui.widgets.chat_widget import ChatWidget
from src.ui.windows.steganography_window import SteganographyWindow


# Data tambahan pada item daftar chat (kontak atau grup)
ROLE_KIND = Qt.ItemDataRole.UserRole + 1    # "user" atau "group"
ROLE_LABEL = Qt.ItemDataRole.UserRole + 2   # teks untuk pencarian


class MainWindow(QMainWindow):

    def __init__(self, username="User"):
        super().__init__()

        self.username = username

        self.text_encryption = TextEncryption()
        self.file_encryption = FileEncryption()

        # Penyimpanan sementara pesan
        self.encrypted_messages = []
        self.received_messages = []

        # File masuk yang belum diunduh
        self.pending_downloads = {}

        # Grup dari server: {group_id: {"id", "name", "owner", "members"}}
        self.groups = {}

        # Pengguna yang sedang online (dari server)
        self.online_users = []

        # Nama grup yang baru dibuat, dipilih otomatis saat daftar grup masuk
        self.pending_group_name = None

        # Network client
        self.network_client = MessengerClient(
            self,
            username=self.username
        )

        # ==================================
        # NETWORK SIGNALS
        # ==================================

        self.network_client.users_updated.connect(
            self.handle_users_updated
        )

        self.network_client.connected.connect(
            self.handle_connected
        )

        self.network_client.registered.connect(
            self.handle_registered
        )

        self.network_client.message_received.connect(
            self.handle_message_received
        )

        self.network_client.file_received.connect(
            self.handle_file_received
        )

        self.network_client.file_sent.connect(
            self.handle_file_delivered
        )

        self.network_client.message_sent.connect(
            self.handle_message_delivered
        )

        self.network_client.error_occurred.connect(
            self.handle_network_error
        )

        self.network_client.disconnected.connect(
            self.handle_disconnected
        )

        self.network_client.key_established.connect(
            self.handle_key_established
        )

        self.network_client.groups_updated.connect(
            self.handle_groups_updated
        )

        self.network_client.group_message_received.connect(
            self.handle_group_message_received
        )

        self.network_client.group_file_received.connect(
            self.handle_group_file_received
        )

        # ==================================
        # DONGLE MONITORING
        # ==================================
        self.dongle_monitor = get_dongle_monitor()
        self.dongle_monitor.dongle_valid.connect(self.handle_dongle_valid)
        self.dongle_monitor.dongle_invalid.connect(self.handle_dongle_invalid)


        # ==================================
        # WINDOW
        # ==================================

        self.setWindowTitle("Secure Messenger")
        fit_to_screen(self, 0.82, 0.88, min_size=(860, 560), max_size=(1600, 1000))

        self.init_ui()
        self.load_contacts()

        self.connect_to_server()

    # ==================================
    # NETWORK CONNECTION
    # ==================================

    def connect_to_server(self):

        try:

            host, port = load_server_config()

            print(f"[NETWORK] Connecting to {host}:{port}")

            success = self.network_client.connect_to_server(
                host=host,
                port=port,
                username=self.username
            )

            if not success:
                print("[NETWORK] Failed to connect to server.")

        except Exception as error:

            QMessageBox.critical(
                self,
                "Connection Error",
                f"Gagal terhubung ke server:\n{error}"
            )

    def handle_connected(self):

        print(
            f"[NETWORK] {self.username} connected to server"
        )

        self.connection_status_label.setText(
            "●  Connected to server"
        )

    def handle_registered(self, username):

        print(
            f"[NETWORK] Registered as {username}"
        )

        self.connection_status_label.setText(
            "●  Online"
        )

        self.update_contact_status()

    def handle_disconnected(self):

        print("[NETWORK] Disconnected from server")

        self.connection_status_label.setText(
            "●  Disconnected"
        )

        self.chat_widget.contact_status.setText(
            "●  Server disconnected"
        )

    def handle_network_error(self, error):

        print("[NETWORK ERROR]", error)

        self.connection_status_label.setText(
            "●  Connection error"
        )

        QMessageBox.warning(
            self,
            "Network Error",
            str(error)
        )

    # ==================================
    # KEY EXCHANGE
    # ==================================

    def handle_key_established(self, username):

        print(
            f"[KEY EXCHANGE] Shared key established with {username}"
        )

        if username == self.chat_widget.current_contact:

            self.update_contact_status()

            self.load_conversation_history(username)

        group = self.groups.get(self.chat_widget.current_group)

        if group and any(
            member.casefold() == username.casefold()
            for member in group["members"]
        ):

            self.update_contact_status()

            self.load_group_history(group["id"])

    def update_contact_status(self):

        if self.chat_widget.current_group:

            self.update_group_status(self.chat_widget.current_group)

            return

        recipient = self.chat_widget.current_contact

        if not recipient:
            return

        if not self.network_client.running:

            self.chat_widget.contact_status.setText(
                "●  Server disconnected"
            )

            return

        shared_key = self.network_client.get_shared_key(
            recipient
        )

        if shared_key is not None:

            self.chat_widget.contact_status.setText(
                "●  Encrypted connection established"
            )

        else:

            self.chat_widget.contact_status.setText(
                "●  Waiting for key exchange..."
            )

    # ==================================
    # USER INTERFACE
    # ==================================

    def init_ui(self):

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)

        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ==================================
        # SIDEBAR
        # ==================================

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(300)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(20, 25, 20, 20)
        sidebar_layout.setSpacing(15)

        brand = QLabel("⬡  SECURE MESSENGER")
        brand.setObjectName("brand")
        sidebar_layout.addWidget(brand)

        subtitle = QLabel("Private communication")
        subtitle.setObjectName("sidebarSubtitle")
        sidebar_layout.addWidget(subtitle)

        # PROFILE

        profile = QFrame()
        profile.setObjectName("profileCard")

        profile_layout = QHBoxLayout(profile)
        profile_layout.setContentsMargins(12, 12, 12, 12)

        avatar = QLabel(self.username[:1].upper())
        avatar.setObjectName("avatar")

        profile_info = QVBoxLayout()

        username_label = QLabel(self.username)
        username_label.setObjectName("profileName")

        self.connection_status_label = QLabel(
            "●  Connecting..."
        )
        self.connection_status_label.setObjectName(
            "onlineStatus"
        )

        profile_info.addWidget(username_label)
        profile_info.addWidget(self.connection_status_label)

        profile_layout.addWidget(avatar)
        profile_layout.addLayout(profile_info)
        profile_layout.addStretch()

        sidebar_layout.addSpacing(15)
        sidebar_layout.addWidget(profile)

        # SEARCH

        self.search_input = QLineEdit()
        self.search_input.setObjectName("searchInput")
        self.search_input.setPlaceholderText(
            "Search conversations..."
        )

        self.search_input.textChanged.connect(
            self.filter_contacts
        )

        sidebar_layout.addSpacing(10)
        sidebar_layout.addWidget(self.search_input)

        # CONVERSATION TITLE

        conversation_header = QLabel("MESSAGES")
        conversation_header.setObjectName("sectionTitle")

        self.new_group_button = QPushButton("+ Group")
        self.new_group_button.setObjectName("newGroupButton")
        self.new_group_button.setToolTip("Buat chat grup baru")
        self.new_group_button.setFixedHeight(28)
        self.new_group_button.clicked.connect(
            self.open_create_group_dialog
        )

        header_row = QHBoxLayout()
        header_row.addWidget(conversation_header)
        header_row.addStretch()
        header_row.addWidget(self.new_group_button)

        sidebar_layout.addSpacing(15)
        sidebar_layout.addLayout(header_row)

        # CONTACT LIST

        self.contact_list = QListWidget()
        self.contact_list.setObjectName("contactList")

        self.contact_list.currentItemChanged.connect(
            self.select_contact
        )

        sidebar_layout.addWidget(self.contact_list)

        # Footer

        sidebar_footer = QLabel("END-TO-END SECURITY")
        sidebar_footer.setObjectName("sidebarFooter")
        sidebar_footer.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        sidebar_layout.addWidget(sidebar_footer)

        # ==================================
        # CHAT WIDGET
        # ==================================

        self.chat_widget = ChatWidget()

        self.chat_widget.message_sent.connect(
            self.handle_message_sent
        )

        self.chat_widget.file_selected.connect(
            self.handle_file_selected
        )

        self.chat_widget.file_download_requested.connect(
            self.handle_file_download
        )

        self.chat_widget.steganography_requested.connect(
            self.open_steganography
        )
        self.chat_widget.security_button.clicked.connect(
            self.open_security_dialog
        )

        # ==================================
        # MAIN LAYOUT
        # ==================================

        main_layout.addWidget(sidebar)
        main_layout.addWidget(self.chat_widget, 1)

        # ==================================
        # STYLING
        # ==================================

        self.setStyleSheet("""

            QMainWindow {
                background-color: #0b1120;
            }

            QWidget#central {
                background-color: #0b1120;
            }

            QFrame#sidebar {
                background-color: #111c30;
                border-right: 1px solid #24334d;
            }

            QLabel#brand {
                color: #60a5fa;
                font-size: 15px;
                font-weight: bold;
                letter-spacing: 1px;
            }

            QLabel#sidebarSubtitle {
                color: #64748b;
                font-size: 11px;
            }

            QFrame#profileCard {
                background-color: #1a2940;
                border: 1px solid #293a56;
                border-radius: 10px;
            }

            QLabel#avatar {
                background-color: #2563eb;
                color: white;
                min-width: 40px;
                max-width: 40px;
                min-height: 40px;
                max-height: 40px;
                border-radius: 20px;
                font-size: 17px;
                font-weight: bold;
                qproperty-alignment: AlignCenter;
            }

            QLabel#profileName {
                color: #f1f5f9;
                font-size: 13px;
                font-weight: bold;
            }

            QLabel#onlineStatus {
                color: #34d399;
                font-size: 10px;
            }

            QLineEdit#searchInput {
                background-color: #0b1528;
                color: white;
                border: 1px solid #293a56;
                border-radius: 8px;
                padding: 10px;
                font-size: 12px;
                min-height: 22px;
            }

            QLineEdit#searchInput:focus {
                border: 1px solid #3b82f6;
            }

            QLabel#sectionTitle {
                color: #64748b;
                font-size: 10px;
                font-weight: bold;
                letter-spacing: 2px;
            }

            QListWidget#contactList {
                background-color: transparent;
                border: none;
                outline: none;
                color: #cbd5e1;
                font-size: 13px;
            }

            QListWidget#contactList::item {
                padding: 16px 12px;
                border-radius: 8px;
                margin-bottom: 5px;
            }

            QListWidget#contactList::item:hover {
                background-color: #1a2940;
            }

            QListWidget#contactList::item:selected {
                background-color: #1d3558;
                color: #60a5fa;
                border-left: 3px solid #3b82f6;
            }

            QPushButton#newGroupButton {
                background-color: #172c45;
                color: #60a5fa;
                border: 1px solid #29466b;
                border-radius: 7px;
                padding: 0px 12px;
                font-size: 11px;
                font-weight: bold;
            }

            QPushButton#newGroupButton:hover {
                background-color: #203b5c;
            }

            QLabel#sidebarFooter {
                color: #475569;
                font-size: 9px;
                letter-spacing: 1px;
                padding: 10px;
            }

        """)

    # ==================================
    # CONTACT MANAGEMENT
    # ==================================

    def load_contacts(self):

        self.contact_list.clear()

    def handle_users_updated(self, users):

        self.online_users = [
            name for name in users
            if isinstance(name, str)
        ]

        self.refresh_chat_list()

    def handle_groups_updated(self, group_list):

        self.groups = {
            group["id"]: group
            for group in group_list
        }

        self.refresh_chat_list()

        # Buka grup yang baru saja dibuat oleh pengguna ini
        if self.pending_group_name is not None:

            for group in reversed(group_list):

                if (
                    group["name"] == self.pending_group_name
                    and str(group.get("owner", "")).casefold()
                    == self.username.casefold()
                ):

                    self.pending_group_name = None
                    self.select_chat_item("group", group["id"])

                    break

    def refresh_chat_list(self):
        """Susun ulang daftar chat: grup di atas, lalu pengguna online."""

        current_contact = self.chat_widget.current_contact
        current_group = self.chat_widget.current_group

        self.contact_list.blockSignals(True)
        self.contact_list.clear()

        selected_item = None

        for group_id, group in self.groups.items():

            item = QListWidgetItem(f"👥   {group['name']}")

            item.setData(Qt.ItemDataRole.UserRole, group_id)
            item.setData(ROLE_KIND, "group")
            item.setData(ROLE_LABEL, group["name"])

            self.contact_list.addItem(item)

            if current_group == group_id:
                selected_item = item

        for name in self.online_users:

            if name.casefold() == self.username.casefold():
                continue

            item = QListWidgetItem(
                f"●   {name}"
            )

            item.setData(
                Qt.ItemDataRole.UserRole,
                name
            )
            item.setData(ROLE_KIND, "user")
            item.setData(ROLE_LABEL, name)

            self.contact_list.addItem(item)

            if (
                current_contact
                and name.casefold() == current_contact.casefold()
            ):
                selected_item = item

        self.contact_list.blockSignals(False)

        if selected_item is not None:

            self.contact_list.setCurrentItem(selected_item)

        elif self.contact_list.count() > 0:

            self.contact_list.setCurrentRow(0)

        else:

            self.chat_widget.set_contact(None)
            self.chat_widget.clear_messages()

            self.chat_widget.add_message(
                "Belum ada pengguna lain yang online.",
                outgoing=False
            )

    def select_chat_item(self, kind, key):

        for index in range(self.contact_list.count()):

            item = self.contact_list.item(index)

            if (
                item.data(ROLE_KIND) == kind
                and item.data(Qt.ItemDataRole.UserRole) == key
            ):

                self.contact_list.setCurrentItem(item)

                return

    def filter_contacts(self, text):

        for index in range(self.contact_list.count()):

            item = self.contact_list.item(index)

            label = item.data(ROLE_LABEL) or ""

            item.setHidden(
                text.lower() not in label.lower()
            )

    def select_contact(self, current, previous):

        if current is None:
            return

        name = current.data(
            Qt.ItemDataRole.UserRole
        )

        if current.data(ROLE_KIND) == "group":

            group = self.groups.get(name)

            if group is None:
                return

            self.chat_widget.set_group(name, group["name"])

            self.update_contact_status()

            self.load_group_history(name)

            return

        self.chat_widget.set_contact(name)

        self.update_contact_status()

        self.load_conversation_history(name)

    # ==================================
    # LOAD CONVERSATION HISTORY
    # ==================================

    
    def load_conversation_history(self, contact):

        try:

            messages = get_conversation(
                self.username,
                contact
            )

            self.chat_widget.clear_messages()

            shared_key = self.network_client.get_shared_key(
                contact
            )

            if shared_key is None:

                self.chat_widget.add_message(
                    "Menunggu pertukaran kunci untuk membuka riwayat pesan.",
                    outgoing=False
                )

                return

            # ==================================
            # LOAD TEXT MESSAGES
            # ==================================

            for message in messages:

                try:

                    plaintext = self.text_encryption.decrypt(
                        message["ciphertext"],
                        shared_key
                    )

                    outgoing = (
                        message["sender"].casefold()
                        == self.username.casefold()
                    )

                    self.chat_widget.add_message(
                        plaintext,
                        outgoing=outgoing
                    )

                except Exception as error:

                    print(
                        f"[HISTORY DECRYPTION ERROR] "
                        f"Message ID {message['id']}: {error}"
                    )

                    self.chat_widget.add_message(
                        "[Pesan tidak dapat didekripsi]",
                        outgoing=(
                            message["sender"].casefold()
                            == self.username.casefold()
                        )
                    )

            # ==================================
            # LOAD FILE MESSAGES
            # ==================================

            self.load_file_messages(contact)

            if not messages and not get_media_conversation(
                self.username,
                contact
            ):

                self.chat_widget.add_message(
                    f"Percakapan dengan {contact} dimulai.",
                    outgoing=False
                )

        except Exception as error:

            print("[DATABASE ERROR]", error)

            QMessageBox.warning(
                self,
                "Database Error",
                f"Gagal memuat riwayat percakapan:\n{error}"
            )


    def load_file_messages(self, contact):

        from src.database.db import get_media_conversation
        import json

        messages = get_media_conversation(self.username, contact)

        shared_key = self.network_client.get_shared_key(contact)

        if not shared_key:
            return

        for message in messages:
            try:
                file_id = str(message["id"])
                ciphertext = message["ciphertext"]
                file_name = message["filename"]
                
                file_name_dec, file_data = self.file_encryption.decrypt_file(
                    ciphertext,
                    shared_key
                )

                self.pending_downloads[file_id] = {
                    "sender": message["sender"],
                    "recipient": message["recipient"],
                    "file_name": file_name_dec,
                    "ciphertext": ciphertext
                }

                outgoing = message["sender"] == self.username

                self.chat_widget.add_file_message(
                    file_id,
                    file_name_dec,
                    len(file_data),
                    outgoing=outgoing
                )

            except Exception as e:
                print(f"Gagal memuat file {message.get('id')}: {e}")

    # ==================================
    # MESSAGE SENDING
    # ==================================

    def handle_message_sent(self, message):

        if self.chat_widget.current_group:

            self.send_group_message(message)

            return

        recipient = self.chat_widget.current_contact

        if not recipient:
            return

        try:

            if not self.network_client.running:
                raise ConnectionError(
                    "Belum terhubung ke server."
                )

            shared_key = self.network_client.get_shared_key(
                recipient
            )

            if shared_key is None:

                raise ConnectionError(
                    f"Shared key dengan {recipient} "
                    "belum tersedia. Tunggu pertukaran kunci selesai."
                )

            encrypted_message = self.text_encryption.encrypt(
                message,
                shared_key
            )

            success = self.network_client.send_message(
                recipient,
                encrypted_message
            )

            if not success:
                raise ConnectionError(
                    "Server gagal menerima pesan."
                )

            self.encrypted_messages.append({
                "sender": self.username,
                "recipient": recipient,
                "ciphertext": encrypted_message,
            })

            try:

                save_message(
                    self.username,
                    recipient,
                    encrypted_message
                )

                print(
                    "[DATABASE] Outgoing message saved."
                )

                # Rekording ke blockchain hash chain (opsional, tidak menghentikan alur kirim)
                try:
                    from src.security.blockchain import record_outgoing_message
                    record_outgoing_message(self.username, recipient, encrypted_message)
                    print("[BLOCKCHAIN] Pesan tercatat ke rantai.")
                except Exception as blockchain_error:
                    print(f"[BLOCKCHAIN WARNING] Gagal merecord: {blockchain_error}")

            except Exception as database_error:

                print(
                    "[DATABASE ERROR]",
                    database_error
                )

                QMessageBox.warning(
                    self,
                    "Storage Warning",
                    "Pesan sudah dikirim ke server, "
                    "tetapi gagal disimpan ke database."
                )

            print("\n========== SECURE MESSAGE ==========")
            print(f"Sender    : {self.username}")
            print(f"Recipient : {recipient}")
            print(f"Original  : {message}")
            print(f"Ciphertext: {encrypted_message}")
            print("Status    : Encrypted and sent")
            print("====================================\n")

        except Exception as error:

            QMessageBox.warning(
                self,
                "Message Error",
                f"Gagal mengirim pesan:\n{error}"
            )

    # ==================================
    # MESSAGE RECEIVING
    # ==================================

    def handle_message_received(self, sender, ciphertext):

        print("\n========== INCOMING MESSAGE ==========")
        print(f"Sender    : {sender}")
        print(f"Ciphertext: {ciphertext}")
        print("======================================\n")

        try:

            shared_key = self.network_client.get_shared_key(
                sender
            )

            if shared_key is None:

                raise ValueError(
                    f"Shared key dengan {sender} belum tersedia."
                )

            plaintext = self.text_encryption.decrypt(
                ciphertext,
                shared_key
            )

            self.received_messages.append({
                "sender": sender,
                "recipient": self.username,
                "ciphertext": ciphertext,
                "plaintext": plaintext,
            })

            try:

                save_message(
                    sender,
                    self.username,
                    ciphertext
                )

                print(
                    "[DATABASE] Incoming message saved."
                )

                # Rekording ke blockchain hash chain (opsional, tidak menghentikan alur terima)
                try:
                    from src.security.blockchain import record_incoming_message
                    record_incoming_message(sender, self.username, ciphertext)
                    print("[BLOCKCHAIN] Pesan masuk tercatat ke rantai.")
                except Exception as blockchain_error:
                    print(f"[BLOCKCHAIN WARNING] Gagal merecord incoming: {blockchain_error}")

            except Exception as database_error:

                print(
                    "[DATABASE ERROR]",
                    database_error
                )

                QMessageBox.warning(
                    self,
                    "Storage Warning",
                    "Pesan berhasil diterima, "
                    "tetapi gagal disimpan ke database."
                )

            print(
                f"[DECRYPTED] Message from {sender}: {plaintext}"
            )

            if sender == self.chat_widget.current_contact:

                self.chat_widget.add_message(
                    plaintext,
                    outgoing=False
                )

            else:

                QMessageBox.information(
                    self,
                    "New Message",
                    f"Pesan baru dari {sender}:\n\n{plaintext}"
                )

        except Exception as error:

            print(
                f"[DECRYPTION ERROR] {error}"
            )

            QMessageBox.warning(
                self,
                "Decryption Error",
                f"Gagal mendekripsi pesan dari {sender}:\n{error}"
            )

    # ==================================
    # MESSAGE DELIVERY
    # ==================================

    def handle_message_delivered(self, recipient):

        print(
            f"[NETWORK] Message successfully forwarded to {recipient}"
        )

    # ==================================
    # FILE SENDING
    # ==================================

    
    def handle_file_selected(self, file_path):

        if self.chat_widget.current_group:

            self.send_group_file(file_path)

            return

        recipient = self.chat_widget.current_contact

        if not recipient:

            QMessageBox.warning(
                self,
                "Pilih Kontak",
                "Pilih kontak atau grup terlebih dahulu sebelum mengirim file."
            )

            return

        try:

            if not self.network_client.running:

                raise ConnectionError(
                    "Belum terhubung ke server."
                )

            shared_key = self.network_client.get_shared_key(
                recipient
            )

            if shared_key is None:

                raise ConnectionError(
                    f"Shared key dengan {recipient} belum tersedia."
                )

            path = Path(file_path)

            file_name = path.name
            file_size = path.stat().st_size

            # Enkripsi file
            encrypted_file = self.file_encryption.encrypt_file(
                file_path,
                shared_key
            )

            # Kirim ke penerima
            success = self.network_client.send_file(
                recipient,
                encrypted_file
            )

            if not success:

                raise ConnectionError(
                    "File gagal dikirim ke server."
                )

            # Simpan ciphertext ke database lokal pengirim
            media_id = save_media_message(
                self.username,
                recipient,
                file_name,
                encrypted_file
            )

            print(
                f"[DATABASE] Outgoing file saved. ID: {media_id}"
            )

            # Tampilkan file di chat
            self.chat_widget.add_file_message(
                str(media_id),
                file_name,
                file_size,
                outgoing=True
            )

            print(
                f"[FILE] Encrypted file sent to {recipient}: {file_name}"
            )

        except Exception as error:

            QMessageBox.warning(
                self,
                "File Error",
                f"Gagal mengirim atau menyimpan file:\n{error}"
            )


    # ==================================
    # FILE RECEIVING
    # ==================================

    
    def handle_file_received(self, sender, ciphertext):

        try:

            shared_key = self.network_client.get_shared_key(
                sender
            )

            if shared_key is None:

                raise ValueError(
                    f"Shared key dengan {sender} belum tersedia."
                )

            # Verifikasi ciphertext dengan mendekripsi file
            file_name, file_data = self.file_encryption.decrypt_file(
                ciphertext,
                shared_key
            )

            file_name = Path(file_name).name

            # Simpan ciphertext ke database penerima
            media_id = save_media_message(
                sender,
                self.username,
                file_name,
                ciphertext
            )

            file_id = str(media_id)

            # Simpan referensi ciphertext untuk tombol download
            self.pending_downloads[file_id] = {
                "ciphertext": ciphertext,
                "sender": sender,
                "recipient": self.username,
                "file_name": file_name
            }

            # Tampilkan bubble jika kontak sedang dibuka
            if (
                self.chat_widget.current_contact
                and sender.casefold()
                == self.chat_widget.current_contact.casefold()
            ):

                self.chat_widget.add_file_message(
                    file_id,
                    file_name,
                    len(file_data),
                    outgoing=False
                )

            else:

                QMessageBox.information(
                    self,
                    "File Baru",
                    f"File baru diterima dari {sender}:\n{file_name}"
                )

            print(
                f"[DATABASE] Incoming file saved. ID: {media_id}"
            )

        except Exception as error:

            print(
                f"[FILE RECEIVING ERROR] {error}"
            )

            QMessageBox.warning(
                self,
                "File Error",
                f"Gagal menerima atau menyimpan file:\n{error}"
            )


    # ==================================
    # FILE DOWNLOAD
    # ==================================

    
    def handle_file_download(self, file_id):

        file_info = self.pending_downloads.get(str(file_id))

        if not file_info:

            QMessageBox.warning(
                self,
                "File Tidak Tersedia",
                "Data file tidak ditemukan."
            )

            return

        try:

            sender = file_info["sender"]
            recipient = file_info["recipient"]

            # Tentukan kontak untuk mengambil shared key
            if sender.casefold() == self.username.casefold():

                contact = recipient

            else:

                contact = sender

            shared_key = self.network_client.get_shared_key(
                contact
            )

            if shared_key is None:

                raise ValueError(
                    "Shared key belum tersedia."
                )

            # Dekripsi ciphertext
            file_name, file_data = self.file_encryption.decrypt_file(
                file_info["ciphertext"],
                shared_key
            )

            file_name = Path(file_name).name

            # Dialog Save As
            save_path, _ = QFileDialog.getSaveFileName(
                self,
                "Simpan File",
                file_name,
                "All Files (*.*)"
            )

            if not save_path:
                return

            Path(save_path).write_bytes(file_data)

            QMessageBox.information(
                self,
                "Download Berhasil",
                f"File berhasil disimpan:\n{save_path}"
            )

            print(
                f"[FILE] Downloaded: {save_path}"
            )

        except Exception as error:

            QMessageBox.warning(
                self,
                "Download Error",
                f"Gagal mengunduh file:\n{error}"
            )


    # ==================================
    # FILE DELIVERY
    # ==================================

    def handle_file_delivered(self, recipient):

        print(
            f"[NETWORK] Encrypted file successfully forwarded to {recipient}"
        )

    # ==================================
    # GROUP CHAT
    # ==================================
    #
    # Cara kerja enkripsi grup (sederhana, memakai kunci yang sudah ada):
    #   - Setiap pasangan pengguna sudah punya shared key (X25519 + HKDF).
    #   - Pesan/file grup dienkripsi SATU KALI PER ANGGOTA dengan shared key
    #     pengirim-anggota tersebut (teks: Vigenere + AES-GCM, file: ChaCha20).
    #   - Server hanya meneruskan ciphertext dan memeriksa keanggotaan grup.
    #   - Anggota yang offline tidak menerima pesan (belum ada penyimpanan
    #     sementara di server).

    def group_other_members(self, group):

        return [
            member
            for member in group["members"]
            if member.casefold() != self.username.casefold()
        ]

    def is_user_online(self, name):

        return any(
            user.casefold() == name.casefold()
            for user in self.online_users
        )

    def group_delivery_targets(self, group):
        """Kembalikan (siap, belum): anggota yang bisa dikirimi sekarang
        (online dan kunci sudah ada) dan yang belum bisa."""

        ready = []
        missing = []

        for member in self.group_other_members(group):

            if (
                self.is_user_online(member)
                and self.network_client.get_shared_key(member) is not None
            ):
                ready.append(member)
            else:
                missing.append(member)

        return ready, missing

    def update_group_status(self, group_id):

        group = self.groups.get(group_id)

        if group is None:
            return

        if not self.network_client.running:

            self.chat_widget.contact_status.setText(
                "●  Server disconnected"
            )

            return

        ready, missing = self.group_delivery_targets(group)

        online = [
            member
            for member in self.group_other_members(group)
            if self.is_user_online(member)
        ]

        self.chat_widget.contact_status.setText(
            f"●  Grup · {len(group['members'])} anggota · "
            f"{len(online)} online · kunci siap {len(ready)}/{len(online)}"
        )

    def show_group_delivery(self, sent_to, missing):

        text = f"●  Terkirim ke {len(sent_to)} anggota"

        if missing:
            text += f" · belum menerima: {', '.join(missing)}"

        self.chat_widget.contact_status.setText(text)

    # ----------------------------------
    # Buat grup
    # ----------------------------------

    def open_create_group_dialog(self):

        if not self.network_client.running:

            QMessageBox.warning(
                self,
                "Buat Grup",
                "Belum terhubung ke server."
            )

            return

        candidates = [
            name
            for name in self.online_users
            if name.casefold() != self.username.casefold()
        ]

        if not candidates:

            QMessageBox.information(
                self,
                "Buat Grup",
                "Belum ada pengguna lain yang online.\n"
                "Anggota grup harus online saat grup dibuat."
            )

            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Buat Grup Baru")
        dialog.setMinimumSize(360, 440)
        dialog.setModal(True)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Buat Grup Baru")
        title.setObjectName("dialogTitle")
        layout.addWidget(title)

        name_input = QLineEdit()
        name_input.setPlaceholderText("Nama grup")
        name_input.setMaxLength(40)
        name_input.setFixedHeight(38)
        layout.addWidget(name_input)

        members_label = QLabel("Pilih anggota (yang sedang online):")
        members_label.setObjectName("dialogDesc")
        layout.addWidget(members_label)

        member_list = QListWidget()
        member_list.setObjectName("memberSelectionList")

        for name in candidates:

            item = QListWidgetItem(name)
            item.setFlags(
                item.flags() | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, name)

            member_list.addItem(item)

        layout.addWidget(member_list, 1)

        button_row = QHBoxLayout()
        button_row.setSpacing(12)

        cancel_button = QPushButton("Batal")
        cancel_button.setObjectName("cancelButton")
        cancel_button.setFixedHeight(40)
        cancel_button.clicked.connect(dialog.reject)
        button_row.addWidget(cancel_button)

        create_button = QPushButton("Buat Grup")
        create_button.setObjectName("createGroupButton")
        create_button.setFixedHeight(40)
        create_button.setEnabled(False)
        create_button.clicked.connect(dialog.accept)
        button_row.addWidget(create_button)

        layout.addLayout(button_row)

        def checked_members():

            return [
                member_list.item(index).data(Qt.ItemDataRole.UserRole)
                for index in range(member_list.count())
                if member_list.item(index).checkState()
                == Qt.CheckState.Checked
            ]

        def update_create_button():

            create_button.setEnabled(
                bool(name_input.text().strip())
                and bool(checked_members())
            )

        name_input.textChanged.connect(
            lambda _text: update_create_button()
        )
        member_list.itemChanged.connect(
            lambda _item: update_create_button()
        )

        dialog.setStyleSheet("""
            QDialog {
                background-color: #0b1120;
            }
            QLabel#dialogTitle {
                color: #f1f5f9;
                font-size: 18px;
                font-weight: bold;
            }
            QLabel#dialogDesc {
                color: #94a3b8;
                font-size: 12px;
            }
            QLineEdit {
                background-color: #0b1528;
                color: white;
                border: 1px solid #293a56;
                border-radius: 8px;
                padding: 8px;
                font-size: 12px;
            }
            QLineEdit:focus {
                border: 1px solid #3b82f6;
            }
            QListWidget#memberSelectionList {
                background-color: #111c30;
                border: 1px solid #24334d;
                border-radius: 8px;
                color: #cbd5e1;
                font-size: 13px;
            }
            QListWidget#memberSelectionList::item {
                padding: 10px 12px;
                border-bottom: 1px solid #24334d;
            }
            QListWidget#memberSelectionList::item:hover {
                background-color: #1a2940;
            }
            QListWidget#memberSelectionList::indicator {
                width: 16px;
                height: 16px;
                border: 1px solid #475569;
                border-radius: 4px;
                background-color: #0b1528;
            }
            QListWidget#memberSelectionList::indicator:checked {
                background-color: #2563eb;
                border: 1px solid #60a5fa;
            }
            QPushButton#cancelButton {
                background-color: #1e293b;
                color: #cbd5e1;
                border: 1px solid #334155;
                border-radius: 8px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton#cancelButton:hover {
                background-color: #334155;
            }
            QPushButton#createGroupButton {
                background-color: #2563eb;
                color: white;
                border: none;
                border-radius: 8px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton#createGroupButton:hover {
                background-color: #3b82f6;
            }
            QPushButton#createGroupButton:disabled {
                background-color: #334155;
                color: #64748b;
            }
        """)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        group_name = name_input.text().strip()
        members = checked_members()

        if not group_name or not members:
            return

        self.pending_group_name = group_name

        if not self.network_client.create_group(group_name, members):
            self.pending_group_name = None

    # ----------------------------------
    # Kirim pesan teks ke grup
    # ----------------------------------

    def send_group_message(self, message):

        group = self.groups.get(self.chat_widget.current_group)

        if group is None:

            QMessageBox.warning(
                self,
                "Message Error",
                "Data grup tidak ditemukan."
            )

            return

        try:

            if not self.network_client.running:
                raise ConnectionError("Belum terhubung ke server.")

            ready, missing = self.group_delivery_targets(group)

            if not ready:
                raise ConnectionError(
                    "Tidak ada anggota grup yang online dengan "
                    "kunci enkripsi siap."
                )

            msg_id = uuid.uuid4().hex

            sent_to = []
            first_ciphertext = None

            for member in ready:

                shared_key = self.network_client.get_shared_key(member)

                encrypted_message = self.text_encryption.encrypt(
                    message,
                    shared_key
                )

                if not self.network_client.send_group_message(
                    group["id"],
                    msg_id,
                    member,
                    encrypted_message
                ):
                    continue

                sent_to.append(member)

                if first_ciphertext is None:
                    first_ciphertext = encrypted_message

                try:

                    save_group_message(
                        group["id"],
                        msg_id,
                        "text",
                        self.username,
                        member,
                        encrypted_message
                    )

                except Exception as database_error:

                    print("[DATABASE ERROR]", database_error)

            if not sent_to:
                raise ConnectionError("Server gagal menerima pesan.")

            print(
                f"[GROUP] Message to '{group['name']}' sent to: "
                f"{', '.join(sent_to)}"
            )

            # Catat ke blockchain satu kali per pesan grup
            try:

                from src.security.blockchain import record_outgoing_message

                record_outgoing_message(
                    self.username,
                    f"group:{group['id']}",
                    first_ciphertext
                )

            except Exception as blockchain_error:

                print(
                    f"[BLOCKCHAIN WARNING] Gagal merecord: {blockchain_error}"
                )

            self.show_group_delivery(sent_to, missing)

        except Exception as error:

            QMessageBox.warning(
                self,
                "Message Error",
                f"Gagal mengirim pesan grup:\n{error}"
            )

    # ----------------------------------
    # Kirim file ke grup
    # ----------------------------------

    def send_group_file(self, file_path):

        group = self.groups.get(self.chat_widget.current_group)

        if group is None:

            QMessageBox.warning(
                self,
                "File Error",
                "Data grup tidak ditemukan."
            )

            return

        try:

            if not self.network_client.running:
                raise ConnectionError("Belum terhubung ke server.")

            ready, missing = self.group_delivery_targets(group)

            if not ready:
                raise ConnectionError(
                    "Tidak ada anggota grup yang online dengan "
                    "kunci enkripsi siap."
                )

            path = Path(file_path)

            file_name = path.name
            file_size = path.stat().st_size

            msg_id = uuid.uuid4().hex

            sent_to = []
            first_copy = None

            for member in ready:

                shared_key = self.network_client.get_shared_key(member)

                encrypted_file = self.file_encryption.encrypt_file(
                    file_path,
                    shared_key
                )

                if not self.network_client.send_group_file(
                    group["id"],
                    msg_id,
                    member,
                    encrypted_file
                ):
                    continue

                sent_to.append(member)

                row_id = save_group_message(
                    group["id"],
                    msg_id,
                    "file",
                    self.username,
                    member,
                    encrypted_file,
                    filename=file_name
                )

                if first_copy is None:
                    first_copy = (row_id, member, encrypted_file)

            if not sent_to:
                raise ConnectionError("File gagal dikirim ke server.")

            # Salinan milik anggota pertama dipakai untuk bubble pengirim
            file_id = f"g{first_copy[0]}"

            self.pending_downloads[file_id] = {
                "ciphertext": first_copy[2],
                "sender": self.username,
                "recipient": first_copy[1],
                "file_name": file_name
            }

            self.chat_widget.add_file_message(
                file_id,
                file_name,
                file_size,
                outgoing=True
            )

            print(
                f"[GROUP] File '{file_name}' sent to: "
                f"{', '.join(sent_to)}"
            )

            self.show_group_delivery(sent_to, missing)

        except Exception as error:

            QMessageBox.warning(
                self,
                "File Error",
                f"Gagal mengirim atau menyimpan file grup:\n{error}"
            )

    # ----------------------------------
    # Terima pesan teks grup
    # ----------------------------------

    def handle_group_message_received(
        self,
        group_id,
        msg_id,
        sender,
        ciphertext
    ):

        group = self.groups.get(group_id)
        group_name = group["name"] if group else "grup"

        try:

            shared_key = self.network_client.get_shared_key(sender)

            if shared_key is None:

                raise ValueError(
                    f"Shared key dengan {sender} belum tersedia."
                )

            plaintext = self.text_encryption.decrypt(
                ciphertext,
                shared_key
            )

            try:

                save_group_message(
                    group_id,
                    msg_id,
                    "text",
                    sender,
                    self.username,
                    ciphertext
                )

                try:

                    from src.security.blockchain import record_incoming_message

                    record_incoming_message(
                        sender,
                        f"group:{group_id}",
                        ciphertext
                    )

                except Exception as blockchain_error:

                    print(
                        f"[BLOCKCHAIN WARNING] Gagal merecord incoming: "
                        f"{blockchain_error}"
                    )

            except Exception as database_error:

                print("[DATABASE ERROR]", database_error)

                QMessageBox.warning(
                    self,
                    "Storage Warning",
                    "Pesan grup berhasil diterima, "
                    "tetapi gagal disimpan ke database."
                )

            print(
                f"[DECRYPTED] Group '{group_name}' message "
                f"from {sender}: {plaintext}"
            )

            if self.chat_widget.current_group == group_id:

                self.chat_widget.add_message(
                    plaintext,
                    outgoing=False,
                    sender=sender
                )

            else:

                QMessageBox.information(
                    self,
                    "Pesan Grup Baru",
                    f"Pesan baru di grup {group_name} "
                    f"dari {sender}:\n\n{plaintext}"
                )

        except Exception as error:

            print(f"[GROUP DECRYPTION ERROR] {error}")

            QMessageBox.warning(
                self,
                "Decryption Error",
                f"Gagal mendekripsi pesan grup dari {sender}:\n{error}"
            )

    # ----------------------------------
    # Terima file grup
    # ----------------------------------

    def handle_group_file_received(
        self,
        group_id,
        msg_id,
        sender,
        ciphertext
    ):

        group = self.groups.get(group_id)
        group_name = group["name"] if group else "grup"

        try:

            shared_key = self.network_client.get_shared_key(sender)

            if shared_key is None:

                raise ValueError(
                    f"Shared key dengan {sender} belum tersedia."
                )

            # Verifikasi ciphertext dengan mendekripsi file
            file_name, file_data = self.file_encryption.decrypt_file(
                ciphertext,
                shared_key
            )

            file_name = Path(file_name).name

            row_id = save_group_message(
                group_id,
                msg_id,
                "file",
                sender,
                self.username,
                ciphertext,
                filename=file_name
            )

            file_id = f"g{row_id}"

            self.pending_downloads[file_id] = {
                "ciphertext": ciphertext,
                "sender": sender,
                "recipient": self.username,
                "file_name": file_name
            }

            if self.chat_widget.current_group == group_id:

                self.chat_widget.add_file_message(
                    file_id,
                    file_name,
                    len(file_data),
                    outgoing=False,
                    sender=sender
                )

            else:

                QMessageBox.information(
                    self,
                    "File Grup Baru",
                    f"File baru di grup {group_name} "
                    f"dari {sender}:\n{file_name}"
                )

            print(
                f"[DATABASE] Incoming group file saved. ID: {file_id}"
            )

        except Exception as error:

            print(f"[GROUP FILE RECEIVING ERROR] {error}")

            QMessageBox.warning(
                self,
                "File Error",
                f"Gagal menerima atau menyimpan file grup:\n{error}"
            )

    # ----------------------------------
    # Riwayat grup
    # ----------------------------------

    def load_group_history(self, group_id):

        group = self.groups.get(group_id)

        if group is None:
            return

        try:

            rows = get_group_messages(group_id)

            self.chat_widget.clear_messages()

            self.chat_widget.add_message(
                f"Percakapan grup {group['name']} dimulai.",
                outgoing=False
            )

            my_name = self.username.casefold()

            # Satu pesan grup punya satu salinan per penerima.
            # Kelompokkan per msg_id supaya ditampilkan sekali.
            order = []
            copies = {}

            for row in rows:

                is_sender = row["sender"].casefold() == my_name
                is_recipient = row["recipient"].casefold() == my_name

                if not is_sender and not is_recipient:
                    continue

                if row["msg_id"] not in copies:
                    copies[row["msg_id"]] = []
                    order.append(row["msg_id"])

                copies[row["msg_id"]].append(row)

            if order and not any(
                self.network_client.get_shared_key(member) is not None
                for member in self.group_other_members(group)
            ):

                self.chat_widget.add_message(
                    "Menunggu pertukaran kunci untuk membuka riwayat grup.",
                    outgoing=False
                )

                return

            for msg_id in order:

                self.show_group_history_item(copies[msg_id])

        except Exception as error:

            print("[DATABASE ERROR]", error)

            QMessageBox.warning(
                self,
                "Database Error",
                f"Gagal memuat riwayat grup:\n{error}"
            )

    def show_group_history_item(self, candidates):
        """Tampilkan satu pesan grup memakai salinan pertama yang bisa dibuka."""

        my_name = self.username.casefold()

        for row in candidates:

            outgoing = row["sender"].casefold() == my_name

            # Kunci = shared key dengan pihak lawan pada salinan ini
            counterparty = row["recipient"] if outgoing else row["sender"]

            shared_key = self.network_client.get_shared_key(counterparty)

            if shared_key is None:
                continue

            try:

                if row["kind"] == "file":

                    file_name, file_data = self.file_encryption.decrypt_file(
                        row["ciphertext"],
                        shared_key
                    )

                    file_id = f"g{row['id']}"

                    self.pending_downloads[file_id] = {
                        "ciphertext": row["ciphertext"],
                        "sender": row["sender"],
                        "recipient": row["recipient"],
                        "file_name": file_name
                    }

                    self.chat_widget.add_file_message(
                        file_id,
                        file_name,
                        len(file_data),
                        outgoing=outgoing,
                        sender=None if outgoing else row["sender"]
                    )

                else:

                    plaintext = self.text_encryption.decrypt(
                        row["ciphertext"],
                        shared_key
                    )

                    self.chat_widget.add_message(
                        plaintext,
                        outgoing=outgoing,
                        sender=None if outgoing else row["sender"]
                    )

                return

            except Exception as error:

                print(
                    f"[GROUP HISTORY DECRYPTION ERROR] "
                    f"Message ID {row['id']}: {error}"
                )

        self.chat_widget.add_message(
            "[Pesan grup tidak dapat didekripsi]",
            outgoing=False
        )


    # ==================================
    # STEGANOGRAPHY
    # ==================================

    def open_steganography(self):
        """Open the Steganography Window."""
        self.stego_window = SteganographyWindow(self)
        self.stego_window.stego_image_ready.connect(
            self._on_stego_image_ready
        )
        self.stego_window.show()

    def open_security_dialog(self):
        """Open the Security Dialog with blockchain integrity check."""
        from src.ui.widgets.security_dialog import SecurityDialog
        self.security_dialog = SecurityDialog(self)
        # Show chain data if available
        from src.security.blockchain import get_chain
        chain = get_chain()
        self.security_dialog.show_chain_data(chain)
        self.security_dialog.show()

    def _on_stego_image_ready(self, stego_path: str):
        """Handle stego image ready to send - show contact selection."""
        self._show_contact_selection_for_stego(stego_path)

    def _show_contact_selection_for_stego(self, stego_path: str):
        """Show dialog to select contact for sending stego image."""
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget, QListWidgetItem, QLineEdit
        from PySide6.QtCore import Qt

        dialog = QDialog(self)
        dialog.setWindowTitle("Kirim ke Kontak")
        dialog.setMinimumSize(360, 400)
        dialog.resize(400, 500)
        dialog.setModal(True)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Title
        title = QLabel("Pilih Penerima")
        title.setObjectName("dialogTitle")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # Description
        desc = QLabel(
            f"Kirim gambar steganography ke percakapan:\n"
            f"<b>{Path(stego_path).name}</b>"
        )
        desc.setObjectName("dialogDesc")
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignCenter)
        layout.addWidget(desc)

        # Search
        search_input = QLineEdit()
        search_input.setPlaceholderText("Cari kontak...")
        search_input.setFixedHeight(36)
        layout.addWidget(search_input)

        # Contact list
        contact_list = QListWidget()
        contact_list.setObjectName("contactSelectionList")

        # Get current online users from chat widget
        current_users = []
        for i in range(self.contact_list.count()):
            item = self.contact_list.item(i)

            # Grup belum didukung untuk pengiriman gambar steganografi
            if item.data(ROLE_KIND) == "group":
                continue

            username = item.data(Qt.ItemDataRole.UserRole)
            if username and username.casefold() != self.username.casefold():
                current_users.append(username)

        for user in current_users:
            item = QListWidgetItem(f"●  {user}")
            item.setData(Qt.ItemDataRole.UserRole, user)
            contact_list.addItem(item)

        if not current_users:
            item = QListWidgetItem("Tidak ada kontak online")
            item.setFlags(item.flags() & ~Qt.ItemIsEnabled)
            contact_list.addItem(item)

        layout.addWidget(contact_list, 1)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(12)

        cancel_btn = QPushButton("Batal")
        cancel_btn.setObjectName("cancelButton")
        cancel_btn.setFixedHeight(40)
        cancel_btn.clicked.connect(dialog.reject)
        btn_layout.addWidget(cancel_btn)

        send_btn = QPushButton("Kirim")
        send_btn.setObjectName("sendContactButton")
        send_btn.setFixedHeight(40)
        send_btn.setEnabled(bool(current_users))
        btn_layout.addWidget(send_btn)

        layout.addLayout(btn_layout)

        # Search filter
        def filter_contacts(text):
            for i in range(contact_list.count()):
                item = contact_list.item(i)
                username = item.data(Qt.ItemDataRole.UserRole)
                if username:
                    item.setHidden(text.lower() not in username.lower())

        search_input.textChanged.connect(filter_contacts)

        # Handle send
        def on_send():
            current = contact_list.currentItem()
            if not current:
                return
            recipient = current.data(Qt.ItemDataRole.UserRole)
            if not recipient:
                return
            dialog.accept()
            self._send_stego_image(stego_path, recipient)

        send_btn.clicked.connect(on_send)
        contact_list.itemDoubleClicked.connect(lambda _: on_send())

        dialog.setStyleSheet("""
            QDialog {
                background-color: #0b1120;
            }
            QLabel#dialogTitle {
                color: #f1f5f9;
                font-size: 18px;
                font-weight: bold;
            }
            QLabel#dialogDesc {
                color: #94a3b8;
                font-size: 12px;
            }
            QLineEdit {
                background-color: #0b1528;
                color: white;
                border: 1px solid #293a56;
                border-radius: 8px;
                padding: 8px;
                font-size: 12px;
            }
            QLineEdit:focus {
                border: 1px solid #3b82f6;
            }
            QListWidget#contactSelectionList {
                background-color: #111c30;
                border: 1px solid #24334d;
                border-radius: 8px;
                color: #cbd5e1;
                font-size: 13px;
            }
            QListWidget#contactSelectionList::item {
                padding: 12px 16px;
                border-bottom: 1px solid #24334d;
            }
            QListWidget#contactSelectionList::item:hover {
                background-color: #1a2940;
            }
            QListWidget#contactSelectionList::item:selected {
                background-color: #1d3558;
                color: #60a5fa;
            }
            QPushButton#cancelButton {
                background-color: #1e293b;
                color: #cbd5e1;
                border: 1px solid #334155;
                border-radius: 8px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton#cancelButton:hover {
                background-color: #334155;
            }
            QPushButton#sendContactButton {
                background-color: #10b981;
                color: white;
                border: none;
                border-radius: 8px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton#sendContactButton:hover {
                background-color: #34d399;
            }
            QPushButton#sendContactButton:disabled {
                background-color: #334155;
                color: #64748b;
            }
        """)

        dialog.exec()

    def _send_stego_image(self, stego_path: str, recipient: str):
        """Send stego image as file attachment using existing file encryption."""
        try:
            if not self.network_client.running:
                raise ConnectionError("Belum terhubung ke server.")

            shared_key = self.network_client.get_shared_key(recipient)
            if shared_key is None:
                raise ConnectionError(
                    f"Shared key dengan {recipient} belum tersedia. "
                    "Tunggu pertukaran kunci selesai."
                )

            # Encrypt the stego image file using existing FileEncryption
            encrypted_file = self.file_encryption.encrypt_file(
                stego_path,
                shared_key
            )

            # Send to recipient
            success = self.network_client.send_file(
                recipient,
                encrypted_file
            )

            if not success:
                raise ConnectionError("File gagal dikirim ke server.")

            # Save to local database
            file_name = Path(stego_path).name
            media_id = save_media_message(
                self.username,
                recipient,
                file_name,
                encrypted_file
            )

            print(f"[DATABASE] Outgoing stego image saved. ID: {media_id}")

            # Show in chat
            file_size = Path(stego_path).stat().st_size
            self.chat_widget.add_file_message(
                str(media_id),
                file_name,
                file_size,
                outgoing=True
            )

            QMessageBox.information(
                self,
                "Terkirim",
                f"Gambar steganography berhasil dikirim ke {recipient}."
            )
            self.connection_status_label.setText(f"✓ Stego image terkirim ke {recipient}")

        except Exception as error:
            QMessageBox.warning(
                self,
                "Kirim Gagal",
                f"Gagal mengirim gambar steganography:\n{error}"
            )
            self.connection_status_label.setText("Gagal kirim stego image")

    # ==================================
    # WINDOW CLOSING
    # ==================================

    def closeEvent(self, event):

        if self.network_client:
            self.network_client.disconnect_from_server()


        # Hentikan monitoring dongle
        stop_dongle_monitoring()

        event.accept()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    # ==================================
    # DONGLE MONITOR HANDLERS
    # ==================================

    def handle_dongle_valid(self):
        """Dongle tervalid (terdeteksi) - lanjutkan sesi normal."""
        pass  # Sesi bisa lanjut, tidak perlu action apa-apa

    def handle_dongle_invalid(self):
        """Dongle tidak valid - tutup aplikasi."""
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(
            self,
            "Dongle Tidak Terdeteksi",
            "USB dongle keamanan tidak terdeteksi.\n"
            "Aplikasi akan ditutup."
        )
        # Tutup MainWindow - main.py akan exit
        self.close()

    def handle_session_ended(self):
        """Sesi dihentikan karena dongle hilang."""
        # Sama dengan handle_dongle_invalid, tutup aplikasi
        self.handle_dongle_invalid()
