from django.shortcuts import render

def home(request):
    return render(request, "medicines/home.html")
# Create your views here.
