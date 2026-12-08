"""
Формы создания и редактирования задач:
- TaskCreateForm: создание задачи с выбором пресета ИЛИ ручным вводом времени (в минутах или днях).
- TaskDurationForm: быстрое изменение времени выполнения на странице просмотра задачи.
- TaskTextEditForm: отдельная страница редактирования текста и параметров задачи.
"""
from django import forms
from .models import Priority, Task, TimePreset


class TaskCreateForm(forms.ModelForm):
    """Форма создания задачи с поддержкой пресетов и ручного ввода в минутах/днях."""
    UNIT_CHOICES = [
        ('minutes', 'Минуты'),
        ('days', 'Дни'),
    ]

    preset_choice = forms.ModelChoiceField(
        queryset=TimePreset.objects.all(),
        required=False,
        empty_label='— Выбрать пресет или ввести вручную ниже —',
        label='Быстрый пресет времени',
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    manual_time_value = forms.IntegerField(
        required=False,
        min_value=1,
        label='Или введите время вручную',
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Например: 12'})
    )
    manual_time_unit = forms.ChoiceField(
        choices=UNIT_CHOICES,
        initial='minutes',
        required=False,
        label='Единица измерения',
        widget=forms.Select(attrs={'class': 'form-select'})
    )

    class Meta:
        model = Task
        fields = ('title', 'description', 'priority', 'is_important', 'is_done')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Что нужно сделать?'}),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Подробное описание задачи (необязательно)...'
            }),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'is_important': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_done': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['priority'].queryset = Priority.objects.all()
        self.fields['priority'].empty_label = '— Без приоритета —'

    def clean(self):
        cleaned_data = super().clean()
        preset = cleaned_data.get('preset_choice')
        manual_val = cleaned_data.get('manual_time_value')
        manual_unit = cleaned_data.get('manual_time_unit') or 'minutes'

        if manual_val:
            # Переводим дни в минуты, если выбраны дни
            minutes = manual_val * 1440 if manual_unit == 'days' else manual_val
            cleaned_data['computed_duration_minutes'] = minutes
        elif preset:
            cleaned_data['computed_duration_minutes'] = preset.duration_minutes
        else:
            raise forms.ValidationError(
                'Укажите время на выполнение: выберите пресет или введите число в минутах/днях.'
            )
        return cleaned_data


class TaskDurationForm(forms.Form):
    """Форма быстрого изменения времени выполнения на странице просмотра задачи."""
    UNIT_CHOICES = [
        ('minutes', 'Минуты'),
        ('days', 'Дни'),
    ]

    preset_choice = forms.ModelChoiceField(
        queryset=TimePreset.objects.all(),
        required=False,
        empty_label='— Пресет —',
        label='Выбрать пресет',
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'})
    )
    manual_time_value = forms.IntegerField(
        required=False,
        min_value=1,
        label='Вручную',
        widget=forms.NumberInput(attrs={'class': 'form-control form-control-sm', 'placeholder': 'Число'})
    )
    manual_time_unit = forms.ChoiceField(
        choices=UNIT_CHOICES,
        initial='minutes',
        required=False,
        label='Ед.',
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'})
    )

    def clean(self):
        cleaned_data = super().clean()
        preset = cleaned_data.get('preset_choice')
        manual_val = cleaned_data.get('manual_time_value')
        manual_unit = cleaned_data.get('manual_time_unit') or 'minutes'

        if manual_val:
            cleaned_data['computed_duration_minutes'] = (
                manual_val * 1440 if manual_unit == 'days' else manual_val
            )
        elif preset:
            cleaned_data['computed_duration_minutes'] = preset.duration_minutes
        else:
            raise forms.ValidationError('Выберите пресет или введите новое время.')
        return cleaned_data


class TaskTextEditForm(forms.ModelForm):
    """Страница редактирования текста и параметров существующей задачи."""
    class Meta:
        model = Task
        fields = ('title', 'description', 'priority', 'is_important', 'is_done')
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 6}),
            'priority': forms.Select(attrs={'class': 'form-select'}),
            'is_important': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'is_done': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
