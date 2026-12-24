from pydantic import BaseModel, Field
from typing import Literal

RESTAURANTS = [
    {"name":"Dilli Kitchen", "cuisine":"North Indian", "area":"Hauz Khas"},
    {"name":"Basil & Brick", "cuisine":"Italian", "area":"Saket"},
    {"name":"Wok Street", "cuisine":"Pan-Asian", "area":"Nehru Place"},
]
ZONES = ["Hauz Khas", "Saket", "Nehru Place"]
MENU = [
    ("Butter chicken", 349, False, "Tandoori chicken, tomato gravy and cream"),
    ("Paneer tikka", 279, True, "Smoky cottage cheese, peppers and mint chutney"),
    ("Vegetable biryani", 249, True, "Fragrant basmati rice, vegetables and fried onions"),
    ("Margherita pizza", 329, True, "Fresh basil, mozzarella and tomato"),
    ("Mushroom penne", 299, True, "Creamy garlic sauce and sautéed mushrooms"),
    ("Garlic bread", 149, True, "Toasted baguette with parsley butter"),
    ("Chilli noodles", 239, True, "Stir-fried vegetables, garlic and red chilli"),
    ("Steamed dumplings", 199, True, "Six vegetable dumplings with chilli oil"),
    ("Sesame chicken", 319, False, "Crispy chicken, sesame seeds and spring onions"),
]
DISHES = [dict(id=i,name=name,price=price,veg=veg,description=desc,restaurant=i//3)
          for i,(name,price,veg,desc) in enumerate(MENU)]
FEES = [[29,49,59],[49,29,69],[59,69,29]]


class CartChange(BaseModel):
    item: int = Field(ge=0,le=8)
    quantity: int = Field(ge=0,le=10)
    revision: int = Field(ge=0)


class Checkout(BaseModel):
    zone: int = Field(ge=0,le=2)
    scenario: Literal["success","declined","rejected","retry"] = "success"
    revision: int = Field(ge=0)


class Conflict(Exception):
    pass
