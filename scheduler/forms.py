from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Booking, Resource, UserProfile

User = get_user_model()


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    club_name = forms.CharField(max_length=120, required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email', 'club_name', 'password1', 'password2')

    def clean_email(self):
        email = self.cleaned_data['email']
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
            profile, _created = UserProfile.objects.get_or_create(user=user)
            profile.club_name = self.cleaned_data.get('club_name', '')
            profile.save()
        return user


class BookingForm(forms.ModelForm):
    class Meta:
        model = Booking
        fields = ('resource', 'title', 'start_time', 'end_time', 'notes')
        widgets = {
            'start_time': forms.DateTimeInput(
                attrs={'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M',
            ),
            'end_time': forms.DateTimeInput(
                attrs={'type': 'datetime-local'},
                format='%Y-%m-%dT%H:%M',
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['resource'].queryset = Resource.objects.filter(is_active=True)


class ResourceForm(forms.ModelForm):
    class Meta:
        model = Resource
        fields = ('name', 'resource_type', 'capacity', 'description', 'is_active')


class ProfileUpdateForm(forms.ModelForm):
    """Update only the current user's own, non-privileged account details.

    ``username``, ``role`` and the staff/superuser flags are deliberately kept
    out of ``fields`` so they can never be changed through this form.  Club name
    lives on ``UserProfile`` and is only exposed to student leads.
    """

    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email')

    def __init__(self, *args, **kwargs):
        self.profile = kwargs.pop('profile', None)
        super().__init__(*args, **kwargs)
        self.is_student_lead = bool(
            self.profile
            and self.profile.role == UserProfile.Role.STUDENT_LEAD
        )
        if self.is_student_lead:
            self.fields['club_name'] = forms.CharField(
                max_length=120,
                required=False,
                initial=getattr(self.profile, 'club_name', ''),
                label='Club name',
                help_text='Your club or organization name.',
            )

    def clean_email(self):
        email = self.cleaned_data['email']
        if (
            User.objects.filter(email__iexact=email)
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit and self.is_student_lead and 'club_name' in self.cleaned_data:
            self.profile.club_name = self.cleaned_data['club_name']
            self.profile.save(update_fields=['club_name'])
        return user
