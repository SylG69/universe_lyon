class_name Hud
extends CanvasLayer
## Textes à l'écran et menu de pause.

signal resumed
signal restarted
signal quit_requested

const HELP := "ZQSD : se déplacer   Maj : courir   Espace : sauter   V : vue   P : personnage   F : caméra libre   Échap : pause"

var street := make_label(26)
var message := make_label(20)
var help := make_label(15)
var offer := make_label(22)  # ce que le joueur peut faire ici
var clock := make_label(22)
var menu := CenterContainer.new()
var loading := ColorRect.new()
var loading_text := make_label(24)


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	anchor(street, false, 20)
	anchor(message, false, 70)
	help.text = HELP
	anchor(help, true, 16)
	anchor(offer, true, 90)
	anchor(clock, false, 20)
	clock.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	clock.offset_right = -24

	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 12)
	menu.add_child(column)
	add_button(column, "Reprendre", resumed)
	add_button(column, "Revenir au départ", restarted)
	add_button(column, "Quitter", quit_requested)
	menu.hide()
	add_child(menu)
	menu.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

	loading.color = Color(0.07, 0.09, 0.12)
	add_child(loading)
	loading.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	loading_text.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	loading.add_child(loading_text)
	loading_text.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)


func make_label(size: int) -> Label:
	var label := Label.new()
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.add_theme_font_size_override("font_size", size)
	label.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.7))
	label.add_theme_constant_override("outline_size", 6)
	return label


func anchor(label: Label, bottom: bool, margin: float) -> void:
	add_child(label)
	label.set_anchors_and_offsets_preset(
		Control.PRESET_BOTTOM_WIDE if bottom else Control.PRESET_TOP_WIDE, Control.PRESET_MODE_MINSIZE, int(margin))


func add_button(parent: Node, text: String, action: Signal) -> void:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size = Vector2(260, 48)
	button.pressed.connect(func() -> void: action.emit())
	parent.add_child(button)


func show_message(text: String) -> void:
	message.text = text
	await get_tree().create_timer(3.0).timeout
	if message.text == text:
		message.text = ""
