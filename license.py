from imports import *

class LicenseValidator:
    def __init__(self, license_input):
        self.app_dir = (
            os.path.dirname(sys.executable)
            if getattr(sys, "frozen", False)
            #             else os.path.dirname(os.path.abspath(__file__))
            else os.path.dirname(os.path.abspath(__file__))
        )
        self.license_file = (
            os.path.abspath(license_input)
            if os.path.isabs(license_input)
            else os.path.join(self.app_dir, license_input)
        )
        license_dir = os.path.dirname(self.license_file)
        self.config_file = os.path.join(self.app_dir, "config", "config.ini")
        self.public_key_file = os.path.join(license_dir, "public_key.pem")

    def load_config(self):
        if not os.path.isfile(self.config_file):
            raise FileNotFoundError(
                f"Config file not found: {self.config_file}"
            )

        config = {}
        with open(self.config_file, "r", encoding="utf-8") as config_file:
            for raw_line in config_file:
                line = raw_line.strip()
                if not line or line.startswith(("#", ";")):
                    continue
                if ":" not in line and "=" not in line:
                    continue
                separator = ":" if ":" in line else "="
                key, value = line.split(separator, 1)
                config[key.strip().lower()] = value.strip()

        required_keys = ("generate_license",)
        missing_keys = [key for key in required_keys if not config.get(key)]
        if missing_keys:
            raise ValueError(
                "config.ini not complete: " + ", ".join(missing_keys)
            )
        return config

    @staticmethod
    def get_computer_name():
        computer_name = socket.gethostname().strip()
        if not computer_name:
            raise ValueError("Computer name not found.")
        return computer_name

    @staticmethod
    def get_serial_number():
        try:
            result = subprocess.run(
                ["powershell", "-Command", "(Get-CimInstance Win32_BIOS).SerialNumber"],
                capture_output=True,
                text=True,
                check=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError(f"Failed to read computer serial number: {error}") from error

        serial_number = result.stdout.strip()
        if not serial_number:
            raise ValueError("Computer serial number not found.")
        return serial_number

    def load_license(self):
        if not os.path.isfile(self.license_file):
            raise FileNotFoundError(
                f"File license not found: {self.license_file}"
            )
        try:
            with open(self.license_file, "r", encoding="utf-8") as license_file:
                license_file_data = json.load(license_file)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("Format license.lic is invalid.") from error

        license_data = license_file_data.get("data")
        signature = license_file_data.get("signature")
        if not isinstance(license_data, dict) or not isinstance(signature, str):
            raise ValueError("License must have data and signature.")
        return license_data, signature

    @staticmethod
    def public_key_bytes(public_key):
        return public_key.public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )

    def validate(self):
        config = self.load_config()
        license_data, signature_text = self.load_license()

        if not os.path.isfile(self.public_key_file):
            raise FileNotFoundError(
                f"Public key tidak ditemukan: {self.public_key_file}"
            )
        try:
            with open(self.public_key_file, "rb") as key_file:
                public_key = serialization.load_pem_public_key(key_file.read())
            configured_signature = base64.b64decode(
                config["generate_license"], validate=True
            )
            license_signature = base64.b64decode(signature_text, validate=True)
        except (OSError, ValueError, TypeError) as error:
            raise ValueError(
                "config.ini or public_key.pem is invalid."
            ) from error

        if configured_signature != license_signature:
            raise ValueError(
                "Signature license not match with the config.ini."
            )

        computer_name = self.get_computer_name().strip().upper()
        license_name = str(license_data.get("name_pc", "")).strip().upper()
        if license_name != computer_name:
            raise ValueError("License computer name does not match this computer.")

        computer_serial = self.get_serial_number().strip().upper()
        license_serial = str(license_data.get("serial", "")).strip().upper()
        if license_serial != computer_serial:
            raise ValueError("License serial does not match this computer.")

        try:
            signed_data = json.dumps(
                license_data, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
            public_key.verify(license_signature, signed_data)
        except (InvalidSignature, ValueError, TypeError) as error:
            raise ValueError("Signature license not valid.") from error

        expired_at = license_data.get("expired_at")
        if expired_at:
            try:
                expiration = datetime.fromisoformat(expired_at)
            except (TypeError, ValueError) as error:
                raise ValueError("Format tanggal expired not valid.") from error
            if datetime.now() > expiration:
                raise LicenseExpiredError(
                    "License Expired Date, Please contact by administrator"
                )
        return True


class LicenseExpiredError(ValueError):
    """Raised when the license expiration date has passed."""
