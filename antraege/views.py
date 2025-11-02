from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from .models import Transportantrag
from .forms import TransportantragForm, RegisterForm
from reportlab.pdfgen import canvas
from django.http import HttpResponse
from django.contrib import messages

def home(request):
    recent = Transportantrag.objects.order_by('-datum')[:5]
    return render(request, 'home.html', {'recent': recent})

def register(request):
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            messages.success(request, 'Benutzerkonto erstellt. Bitte einloggen.')
            return redirect('login')
    else:
        form = RegisterForm()
    return render(request, 'registration/register.html', {'form': form})

@login_required
def antrag_neu(request):
    if request.method == 'POST':
        form = TransportantragForm(request.POST)
        if form.is_valid():
            antrag = form.save(commit=False)
            antrag.antragsteller = request.user
            antrag.save()
            messages.success(request, 'Antrag eingereicht.')
            return redirect('meine_antraege')
    else:
        form = TransportantragForm()
    return render(request, 'antrag_form.html', {'form': form})

@login_required
def meine_antraege(request):
    antraege = Transportantrag.objects.filter(antragsteller=request.user).order_by('-datum')
    return render(request, 'antrag_list.html', {'antraege': antraege})

@login_required
def antrag_detail(request, pk):
    antrag = get_object_or_404(Transportantrag, pk=pk)
    return render(request, 'antrag_detail.html', {'antrag': antrag})

@login_required
def genehmigen(request, pk):
    antrag = get_object_or_404(Transportantrag, pk=pk)
    if request.user.is_staff:
        antrag.status = 'genehmigt'
        antrag.save()
        messages.success(request, 'Antrag genehmigt.')
    else:
        messages.error(request, 'Keine Berechtigung.')
    return redirect('antrag_detail', pk=pk)

@login_required
def antrag_pdf(request, pk):
    antrag = get_object_or_404(Transportantrag, pk=pk)
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="genehmigung_{antrag.pk}.pdf"'
    p = canvas.Canvas(response)
    p.setFont("Helvetica", 14)
    p.drawString(80, 800, "Veterinäramt - Transportgenehmigung")
    p.setFont("Helvetica", 11)
    p.drawString(80, 770, f"Antrag ID: {antrag.pk}")
    p.drawString(80, 750, f"Antragsteller: {antrag.antragsteller.get_full_name() or antrag.antragsteller.username}")
    p.drawString(80, 730, f"Tierart: {antrag.tierart}")
    p.drawString(80, 710, f"Anzahl: {antrag.anzahl}")
    p.drawString(80, 690, f"Status: {antrag.status}")
    p.drawString(80, 670, "Begründung:")
    text = p.beginText(80, 650)
    for line in antrag.grund.splitlines():
        text.textLine(line)
    p.drawText(text)
    p.showPage()
    p.save()
    return response
