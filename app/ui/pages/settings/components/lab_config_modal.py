import math
from decimal import ROUND_HALF_UP, Decimal

from PySide6.QtCore import QLocale, Qt, Signal
from PySide6.QtGui import QDoubleValidator, QIntValidator
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.ui.pages.settings.utilities.settings_utils import (
    calculate_stock_concentration,
    format_stock_concentration,
    calculate_available_dispensing_time,
    calculate_total_slow_mixing_duration,
    calculate_total_treatment_duration,
    format_duration,
)

class _FieldError(ValueError):
    """Identify which input needs correction when the operator presses Save."""

    def __init__(self, field: QLineEdit, message: str):
        super().__init__(message)
        self.field = field


class _StockDecimalValidator(QDoubleValidator):
    """Keep an invalid entry visible for correction without accepting it on Save."""

    def validate(self, text: str, pos: int):
        state, text, pos = super().validate(text, pos)
        # Discarding one keystroke can turn "-2" into "2" or "1,5" into "15".
        if state == self.State.Invalid:
            state = self.State.Intermediate
        return state, text, pos

    def fixup(self, text: str) -> str:
        # Leaving the field must never silently round an over-precise value.
        return text


class SequenceInputRow(QFrame):
    """Represents one dynamic row in the Slow Mixing Sequence list."""
    remove_requested = Signal(object)

    def __init__(self, seq_no: int, parent=None):
        super().__init__(parent)
        self.setObjectName("ModalSequenceRow")
        self.seq_no = seq_no

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(10)

        self.badge = QLabel(f"Seq {seq_no}")
        self.badge.setObjectName("SeqBadge")
        self.badge.setFixedWidth(48)

        self.rpm_input = QLineEdit()
        self.rpm_input.setPlaceholderText("RPM")
        self.rpm_input.setValidator(QIntValidator(1, 5000))

        self.duration_input = QLineEdit()
        self.duration_input.setPlaceholderText("Duration (sec)")
        self.duration_input.setValidator(QIntValidator(1, 86400))

        remove_btn = QPushButton("✕")
        remove_btn.setObjectName("RemoveSeqBtn")
        remove_btn.setFixedSize(28, 28)
        remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        remove_btn.clicked.connect(lambda: self.remove_requested.emit(self))

        layout.addWidget(self.badge)
        layout.addWidget(self.rpm_input)
        layout.addWidget(self.duration_input)
        layout.addWidget(remove_btn)

    def set_sequence_number(self, seq_no: int) -> None:
        self.seq_no = seq_no
        self.badge.setText(f"Seq {seq_no}")


class LabConfigModal(QDialog):
    configuration_submitted = Signal(dict)
    

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create Lab Configuration")
        self.setModal(True)
        self.resize(680, 520)
        self.setObjectName("LabConfigModal")

        self._sequence_rows: list[SequenceInputRow] = []
        self._error_target: QWidget | None = None
        self._is_saving = False
        self._setup_ui()

    def _setup_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Scrollable Body
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)

        body = QWidget()
        body.setObjectName("ModalBody")
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(20, 16, 20, 16)
        body_layout.setSpacing(16)

        # profile container
        self.profile_frame = QFrame()
        self.profile_frame.setObjectName('ProfileInputContainer')
        profile_container = QVBoxLayout(self.profile_frame)

        # 0. Profile / Operator Name
        profile_container.addWidget(self._section_heading("General Information"))
        self.name_input = self._labeled_input(
            profile_container, "Operator Name", "e.g. Juan Dela Cruz", is_text=True
        )
        self.name_input.textChanged.connect(self._on_field_edited)

        body_layout.addWidget(self.profile_frame)

        self.analysis_frame = QFrame()
        self.analysis_frame.setObjectName("AnalysisInputContainer")
        analysis_container = QVBoxLayout(self.analysis_frame)

        # 1. Analysis Configuration
        analysis_container.addWidget(self._section_heading("Analysis Configuration"))
        analysis_grid = QGridLayout()
        analysis_grid.setSpacing(12)
        self.stirring_speed_input = self._grid_input(analysis_grid, 0, 0, "Stirring Speed (RPM)")
        self.stirring_dur_input = self._grid_input(analysis_grid, 0, 1, "Stirring Duration (sec)")
        analysis_container.addLayout(analysis_grid)

        body_layout.addWidget(self.analysis_frame)

        # 2. Coagulation Process
        self.coagulation_frame = QFrame()
        self.coagulation_frame.setObjectName('CoagulationInputContainer')
        coagulation_container = QVBoxLayout(self.coagulation_frame)

        coagulation_container.addWidget(self._section_heading("Coagulation Process"))

        flash_box = QFrame()
        flash_box.setObjectName("ModalSubBox")
        flash_layout = QVBoxLayout(flash_box)
        flash_layout.setContentsMargins(14, 12, 14, 12)
        flash_title = QLabel("Flash Mixing Phase")
        flash_title.setObjectName("ModalSubTitle")
        flash_layout.addWidget(flash_title)

        flash_grid = QGridLayout()
        flash_grid.setSpacing(10)
        self.flash_speed_input = self._grid_input(flash_grid, 0, 0, "Speed (RPM)")
        self.flash_dur_input = self._grid_input(flash_grid, 0, 1, "Duration (sec)")
        self.dispense_timing_input = self._grid_input(
            flash_grid, 0, 2, "Dispense Start Time (sec)", minimum=0
        )
        self.dispense_timing_input.setPlaceholderText("0 for immediate start")
        flash_layout.addLayout(flash_grid)

        # This is the remaining flash time. Actual pump runtime depends on the dose.
        self.available_time_label = self._add_preview_row(
            flash_layout, "Available Dispensing Time", "AvailableDispensingTime"
        )
        self.flash_dur_input.textChanged.connect(self._update_dispensing_time)
        self.dispense_timing_input.textChanged.connect(self._update_dispensing_time)
        coagulation_container.addWidget(flash_box)

        # Slow Mixing Sequence Header + Add Button

        slow_box = QFrame()
        slow_box.setObjectName("ModalSubBox")

        slow_layout = QVBoxLayout(slow_box)
        slow_layout.setContentsMargins(14, 12, 14, 12)
        slow_layout.setSpacing(10)

        # Header + Add Button
        seq_header = QHBoxLayout()

        seq_title = QLabel("Slow Mixing Sequence")
        seq_title.setObjectName("ModalSubTitle")

        self.add_seq_btn = QPushButton("+ Add Sequence")
        self.add_seq_btn.setObjectName("AddSequenceBtn")
        self.add_seq_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_seq_btn.clicked.connect(self._add_sequence)

        seq_header.addWidget(seq_title)
        seq_header.addStretch()
        seq_header.addWidget(self.add_seq_btn)

        slow_layout.addLayout(seq_header)

        # Empty Sequence Placeholder
        self.empty_seq_label = QLabel("Add at least one slow mixing sequence before saving.")
        self.empty_seq_label.setObjectName("EmptySeqPlaceholder")
        self.empty_seq_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        slow_layout.addWidget(self.empty_seq_label)

        # Sequences Container
        self.sequences_container = QVBoxLayout()
        self.sequences_container.setSpacing(8)

        slow_layout.addLayout(self.sequences_container)

        # Add Slow Mixing Box to Main Container
        coagulation_container.addWidget(slow_box)

        # Settling Phase
    
        settling_box = QFrame()
        settling_box.setObjectName("ModalSubBox")

        settling_layout = QVBoxLayout(settling_box)
        settling_layout.setContentsMargins(14, 12, 14, 12)
        settling_layout.setSpacing(10)

        settling_title = QLabel("Settling Phase")
        settling_title.setObjectName("ModalSubTitle")
        settling_layout.addWidget(settling_title)
        settling_grid = QGridLayout()
        self.settling_dur_input = self._grid_input(settling_grid, 0, 0, "Settling Time (sec)")
        settling_grid.setColumnStretch(1, 1)
        settling_layout.addLayout(settling_grid)

        coagulation_container.addWidget(settling_box)

        body_layout.addWidget(self.coagulation_frame)

        # 3. Stock Solution Configuration
        self.stock_frame = QFrame()
        self.stock_frame.setObjectName("StockInputContainer")
        stock_container = QVBoxLayout(self.stock_frame)

        stock_container.addWidget(self._section_heading("Stock Solution Configuration"))
        stock_grid = QGridLayout()
        stock_grid.setSpacing(12)
        self.stock_solution_volume_input = self._grid_input(
            stock_grid, 0, 0, "Final Stock Solution Volume (L)", allow_decimal=True, minimum=0.01
        )
        self.stock_solution_volume_input.setPlaceholderText("e.g. 1.00")
        self.alum_mass_input = self._grid_input(
            stock_grid, 0, 1, "Aluminum Sulfate Mass (g)", allow_decimal=True, minimum=0.01
        )
        self.alum_mass_input.setPlaceholderText("e.g. 2.00")
        stock_container.addLayout(stock_grid)

        self.stock_concentration_label = self._add_preview_row(
            stock_container, "Calculated Stock Concentration", "StockConcentration"
        )
        self.stock_solution_volume_input.textChanged.connect(self._update_stock_concentration)
        self.alum_mass_input.textChanged.connect(self._update_stock_concentration)
        body_layout.addWidget(self.stock_frame)

        body_layout.addStretch()
        self.scroll.setWidget(body)
        root.addWidget(self.scroll)

        # Keep validation feedback visible even when the form is scrolled.
        self.error_banner = QLabel()
        self.error_banner.setObjectName("ModalErrorBanner")
        self.error_banner.setWordWrap(True)
        self.error_banner.hide()
        root.addWidget(self.error_banner)

        # Modal Footer
        footer = QFrame()
        footer.setObjectName("ModalFooter")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(20, 12, 20, 12)
        

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("ModalCancelBtn")
        self.cancel_btn.clicked.connect(self.reject)

        self.save_btn = QPushButton("Save Configuration")
        self.save_btn.setObjectName("ModalSaveBtn")
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._handle_submit)

        footer_layout.addWidget(self.cancel_btn)
        footer_layout.addWidget(self.save_btn)
        root.addWidget(footer)

    def _section_heading(self, text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("ModalSectionHeading")
        return lbl

    def _add_preview_row(self, layout: QVBoxLayout, title: str, object_name: str) -> QLabel:
        """Show a read-only calculated value beneath its input fields."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 4, 0, 0)
        caption = QLabel(title)
        caption.setObjectName("InputLabel")
        value = QLabel("—")
        value.setAccessibleName(title)
        value.setObjectName(object_name)
        value.setProperty("invalid", False)  # optional: avoids None != False on first update
        row.addWidget(caption)
        row.addStretch()
        row.addWidget(value)
        layout.addLayout(row)
        return value

    def _labeled_input(self, parent_layout: QVBoxLayout, label_text: str, placeholder: str = "", is_text: bool = False) -> QLineEdit:
        wrapper = QVBoxLayout()
        wrapper.setSpacing(4)
        lbl = QLabel(label_text)
        lbl.setObjectName("InputLabel")
        inp = QLineEdit()
        inp.setPlaceholderText(placeholder)
        if not is_text:
            inp.setValidator(QIntValidator(1, 100000))
        wrapper.addWidget(lbl)  
        wrapper.addWidget(inp)
        parent_layout.addLayout(wrapper)
        return inp

    def _grid_input( # parameters
        self,
        grid: QGridLayout,
        row: int,
        col: int,
        label_text: str,
        allow_decimal: bool = False,
        *,
        minimum: int | float = 1,
        maximum: int | float = 100_000,
    ) -> QLineEdit:
        # main body of the function
        container = QWidget()
        v_layout = QVBoxLayout(container)
        v_layout.setContentsMargins(0, 0, 0, 0)
        v_layout.setSpacing(4)

        lbl = QLabel(label_text)
        lbl.setObjectName("InputLabel")
        inp = QLineEdit()
        if allow_decimal:
            validator = _StockDecimalValidator(float(minimum), float(maximum), 2, inp)
            validator.setNotation(QDoubleValidator.Notation.StandardNotation)
            locale = QLocale.c()
            locale.setNumberOptions(locale.numberOptions() | QLocale.NumberOption.RejectGroupSeparator)
            validator.setLocale(locale)
            inp.setValidator(validator)
        else:
            inp.setValidator(QIntValidator(int(minimum), int(maximum), inp))
        inp.textChanged.connect(self._on_field_edited)

        v_layout.addWidget(lbl)
        v_layout.addWidget(inp)
        grid.addWidget(container, row, col)
        return inp

    def _add_sequence(self) -> None:
        if self._error_target is self.add_seq_btn:
            self._clear_error()
        self.empty_seq_label.hide()
        row = SequenceInputRow(len(self._sequence_rows) + 1)
        row.remove_requested.connect(self._remove_sequence)
        row.rpm_input.textChanged.connect(self._on_field_edited)
        row.duration_input.textChanged.connect(self._on_field_edited)
        self._sequence_rows.append(row)
        self.sequences_container.addWidget(row)
        row.rpm_input.setFocus()

    def _remove_sequence(self, row_widget: SequenceInputRow) -> None:
        # Renumbering can invalidate a previous row-specific error message.
        if any(self._error_target in (r.rpm_input, r.duration_input) for r in self._sequence_rows):
            self._clear_error()
        self._sequence_rows.remove(row_widget)
        self.sequences_container.removeWidget(row_widget)
        row_widget.deleteLater()

        for idx, row in enumerate(self._sequence_rows):
            row.set_sequence_number(idx + 1)

        if not self._sequence_rows:
            self.empty_seq_label.show()

    def _clear_error(self) -> None:
        self._error_target = None
        self.error_banner.hide()

    def _on_field_edited(self, _text: str) -> None:
        if self.sender() is self._error_target:
            self._clear_error()

    def _show_error(self, message: str, target: QWidget | None = None) -> None:
        self._error_target = target
        self.error_banner.setText(message)
        self.error_banner.show()
        if target is not None:
            target.setFocus()
            self.scroll.ensureWidgetVisible(target)

    def _read_sequences(self) -> list[dict[str, int]] | None:
        """Read every inline row. Stop at the first missing or invalid input."""
        if not self._sequence_rows:
            self._show_error("Add at least one slow mixing sequence.", self.add_seq_btn)
            return None

        sequences = []
        for row in self._sequence_rows:
            step = {"sequence_no": row.seq_no}
            for key, label, unit, field in (
                ("rpm", "speed", "RPM", row.rpm_input),
                ("duration", "duration", "seconds", row.duration_input),
            ):
                # A QLineEdit can still contain a partially typed number on Save.
                validator = field.validator()
                value, parsed = validator.locale().toInt(field.text())
                if not parsed or not field.hasAcceptableInput():
                    self._show_error(
                        f"Sequence {row.seq_no} needs a {label} between "
                        f"{validator.bottom():,} and {validator.top():,} {unit}.",
                        field,
                    )
                    return None
                step[key] = value
            sequences.append(step)
        return sequences

    def _parse_int(self, field: QLineEdit, label: str) -> int:
        """Use the same locale and limits for typing, preview and submission."""
        if not field.text().strip():
            raise _FieldError(field, f"{label} is required.")

        validator = field.validator()
        value, parsed = validator.locale().toInt(field.text())
        if not parsed:
            raise _FieldError(field, f"{label} must be a whole number.")
        if not field.hasAcceptableInput():
            raise _FieldError(
                field,
                f"{label} must be between {validator.bottom():,} and {validator.top():,}.",
            )
        return value

    def _read_flash_timing(self) -> tuple[int, int]:
        """Read the duration and start offset in whole seconds for both preview and Save."""
        duration = self._parse_int(self.flash_dur_input, "Flash mixing duration")
        start = self._parse_int(self.dispense_timing_input, "Dispense start time")
        if start >= duration:
            raise _FieldError(
                self.dispense_timing_input,
                f"Start dispensing before flash mixing ends at {duration:,} sec.",
            )
        return duration, start

    def _update_dispensing_time(self) -> None:
        # Either timing field can correct an invalid relationship between the two.
        if self._error_target is self.dispense_timing_input:
            self._clear_error()

        label = self.available_time_label
        warning = ""
        duration_field = self.flash_dur_input
        start_field = self.dispense_timing_input
        if not duration_field.text().strip() or not start_field.text().strip():
            label.setText("—")
        else:
            try:
                duration, start = self._read_flash_timing()
                available_time = calculate_available_dispensing_time(duration, start)

            except _FieldError as exc:
                warning = str(exc)
                if exc.field is duration_field:
                    label.setText("Check duration")
                elif not start_field.hasAcceptableInput():
                    label.setText("Check start time")
                else:
                    label.setText("Impossible to perform dispensing before mixing ends")
            else:
                label.setText(format_duration(available_time, include_breakdown=False))

        self._set_preview_warning(label, warning)

    def _set_preview_warning(self, label: QLabel, warning: str) -> None:
        label.setToolTip(warning)
        if label.property("invalid") != bool(warning):
            label.setProperty("invalid", bool(warning))
            label.style().unpolish(label)
            label.style().polish(label)

    def _parse_float(self, field: QLineEdit, label: str) -> float:
        """Require the same positive, finite decimal for preview and submission."""
        if not field.text().strip():
            raise _FieldError(field, f"{label} is required.")

        validator = field.validator()
        value, parsed = validator.locale().toDouble(field.text())
        if not parsed or not math.isfinite(value):
            raise _FieldError(field, f"Enter {label.lower()} as a number using a decimal point.")
        if value <= 0:
            raise _FieldError(field, f"{label} must be greater than zero.")
        if not field.hasAcceptableInput():
            raise _FieldError(
                field,
                f"{label} must be between {validator.bottom():g} and {validator.top():g} "
                f"with at most {validator.decimals()} decimal places. Use standard notation.",
            )
        return value

    def _read_stock_inputs(self) -> tuple[float, float]:
        """Return the finished stock volume in litres and total alum mass in grams."""
        volume = self._parse_float(self.stock_solution_volume_input, "Final stock solution volume")
        mass = self._parse_float(self.alum_mass_input, "Aluminum sulfate mass")
        return volume, mass

    def _update_stock_concentration(self) -> None:
        label = self.stock_concentration_label
        volume_field = self.stock_solution_volume_input
        mass_field = self.alum_mass_input
        warning = ""
        if not volume_field.text().strip() or not mass_field.text().strip():
            label.setText("—")
        else:
            try:
                volume_l, mass_g = self._read_stock_inputs()
            except _FieldError as exc:
                warning = str(exc)
                label.setText("Check stock volume" if exc.field is volume_field else "Check alum mass")
            else:
                label.setText(format_stock_concentration(calculate_stock_concentration(volume_l,mass_g)))
        self._set_preview_warning(label, warning)

# ================================================================ New method for saving with mock service layer
    def _set_saving_state(self, saving: bool) -> None:
        self._is_saving = saving
        self.scroll.setEnabled(not saving)
        self.cancel_btn.setEnabled(not saving)
        self.save_btn.setEnabled(not saving)
        self.save_btn.setText("Saving..." if saving else "Save Configuration")

    def reject(self) -> None:
        # Escape and Cancel both call reject().
        if not self._is_saving:
            super().reject()

    def closeEvent(self, event) -> None:
        if self._is_saving:
            event.ignore()
            return
        super().closeEvent(event)

    def on_save_success(self) -> None:
        if self._is_saving:
            self._set_saving_state(False)
            self.accept()

    def on_save_failed(self, message: str) -> None:
        if self._is_saving:
            self._set_saving_state(False)
            self._show_error(message)


    def _handle_submit(self) -> None:
        if self._is_saving:
            return
        self._clear_error()

        # Prepare the data for General Information
        name = self.name_input.text().strip()
        if not name:
            self._show_error("Operator name is required.", self.name_input)
            return

        try:
            # Prepare the data Analysis Configuration
            stirring_speed = self._parse_int(self.stirring_speed_input, "Stirring Speed")
            stirring_duration = self._parse_int(self.stirring_dur_input, "Stirring Duration")

            # Prepare the data  Coagulation Process — Flash Mixing
            flash_speed = self._parse_int(self.flash_speed_input, "Flash Mixing Speed")
            flash_duration, dispense_timing = self._read_flash_timing()

            # Prepare the data Coagulation Process — Slow Mixing Sequences
            sequences_payload = self._read_sequences()
            if sequences_payload is None:
                return

            # Prepare the data Coagulation Process — Settling Phase
            settling_duration = self._parse_int(self.settling_dur_input, "Settling Duration")

            # Prepare the data Stock Solution Configuration
            stock_solution_volume_l, alum_mass_g = self._read_stock_inputs()

        except _FieldError as exc:
            self._show_error(str(exc), exc.field)
            return
        except ValueError as exc:
            self._show_error(str(exc))
            return

        payload = {
            "name": name,
            "analysis_config": {
                "stirring_speed": stirring_speed,
                "stirring_duration": stirring_duration,
            },
            "coagulation_config": {
                "flash_mixing_speed": flash_speed,
                "flash_mixing_duration": flash_duration,
                "coagulant_dispense_timing": dispense_timing,
                "slow_mixing_configurations": sequences_payload,
                "settling_duration": settling_duration,
            },
            "concentration_config": {
                "stock_solution_volume_l": stock_solution_volume_l,
                "alum_mass_g": alum_mass_g,
            },
        }

        # Lock before emitting so even an immediate reply sees a pending save.
        self._set_saving_state(True)
        self.configuration_submitted.emit(payload)